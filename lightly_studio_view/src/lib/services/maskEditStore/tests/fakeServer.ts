import type { AnnotationView, CreateAnnotationResponse } from '$lib/api/lightly_studio_local';
import type {
    AnnotationOrigin,
    AnnotationsCache,
    EncodedMask,
    MaskEditApi,
    PixelMask
} from '../types';
import { bitsFromRle, segmentation } from './helpers';

export interface StoredAnnotation {
    bits: string;
    labelName: string;
}

/** A server call that one store sent. */
export interface ServerCall {
    storeIndex: number;
    kind: 'create' | 'update' | 'remove';
    id: string | null;
    bits: string | null;
    labelName: string | null;
    /** True when the store sent it after it was destroyed and had become idle. */
    isAfterDrain: boolean;
}

interface OpenCall {
    call: ServerCall;
    resolve: (value: unknown) => void;
    reject: (error: unknown) => void;
}

/** What `respondOldest`, `failOldest` and `failOldestAfterCommit` did. */
export interface CallResult {
    storeIndex: number;
    isFailed: boolean;
}

/** The sender of server calls: one store. */
export interface ServerClient {
    storeIndex: number;
    /** True once the store is destroyed and idle: it must send nothing more. */
    isDrained: () => boolean;
}

class MissingAnnotationError extends Error {}

/**
 * A server that keeps the annotations that the fake APIs saved. It answers calls in the order the
 * stores sent them. A call commits when it is answered; a failed call commits then or never, so
 * it never commits after the reload that its failure starts (spec §6, Limit).
 */
export function createFakeServer(width: number, initial: Map<string, StoredAnnotation>) {
    const stored = new Map(initial);
    const calls: ServerCall[] = [];
    const openCalls: OpenCall[] = [];
    /** Each pixel that some annotation held since the last `resetHeldPixels`. */
    let heldPixels = new Set<number>();
    let createdCount = 0;
    resetHeldPixels();

    function addHeldPixels(bits: string): void {
        for (const index of setIndices(bits)) heldPixels.add(index);
    }

    function resetHeldPixels(): void {
        heldPixels = new Set();
        for (const { bits } of stored.values()) addHeldPixels(bits);
    }

    function save(id: string, annotation: StoredAnnotation): void {
        stored.set(id, annotation);
        addHeldPixels(annotation.bits);
    }

    /** Commits the call and returns its response; throws when the annotation is gone. */
    function commit(call: ServerCall): unknown {
        if (call.kind === 'create') {
            createdCount += 1;
            const id = `s${createdCount}`;
            const annotation = { bits: call.bits ?? '', labelName: call.labelName ?? '' };
            save(id, annotation);
            return segmentation(id, annotation.bits, annotation.labelName);
        }
        const id = call.id ?? '';
        const existing = stored.get(id);
        if (existing === undefined) throw new MissingAnnotationError(`No annotation ${id}`);
        if (call.kind === 'update') save(id, { ...existing, bits: call.bits ?? '' });
        else stored.delete(id);
        return undefined;
    }

    function record<T>(call: ServerCall): Promise<T> {
        calls.push(call);
        return new Promise<T>((resolve, reject) =>
            openCalls.push({ call, resolve: (value) => resolve(value as T), reject })
        );
    }

    function oldestOpenCall(): OpenCall {
        const open = openCalls.shift();
        if (open === undefined) throw new Error('No open server call');
        return open;
    }

    function rejectCall({ call, reject }: OpenCall): CallResult {
        reject(new Error('server error'));
        return { storeIndex: call.storeIndex, isFailed: true };
    }

    function apiFor({ storeIndex, isDrained }: ServerClient): MaskEditApi {
        const send = <T>(call: Omit<ServerCall, 'storeIndex' | 'isAfterDrain'>) =>
            record<T>({ ...call, storeIndex, isAfterDrain: isDrained() });
        return {
            create: (origin: AnnotationOrigin, mask: EncodedMask) =>
                send<CreateAnnotationResponse>({
                    kind: 'create',
                    id: null,
                    bits: bitsFromRle(mask.rle, width),
                    labelName: labelOf(origin)
                }),
            update: (id: string, mask: EncodedMask) =>
                send<void>({
                    kind: 'update',
                    id,
                    bits: bitsFromRle(mask.rle, width),
                    labelName: null
                }),
            remove: (id: string) => send<void>({ kind: 'remove', id, bits: null, labelName: null })
        };
    }

    return {
        calls,
        apiFor,
        hasOpenCall: () => openCalls.length > 0,
        masks: (): Record<string, string> =>
            Object.fromEntries([...stored].map(([id, { bits }]) => [id, bits])),
        annotations: (): AnnotationView[] =>
            [...stored].map(([id, { bits, labelName }]) => segmentation(id, bits, labelName)),
        heldPixels: (): ReadonlySet<number> => heldPixels,
        resetHeldPixels,
        /** Commits the oldest open call and answers it; it fails when its annotation is gone. */
        respondOldest(): CallResult {
            const { call, resolve, reject } = oldestOpenCall();
            try {
                resolve(commit(call));
                return { storeIndex: call.storeIndex, isFailed: false };
            } catch (error) {
                reject(error);
                return { storeIndex: call.storeIndex, isFailed: true };
            }
        },
        /** Fails the oldest open call before it commits. */
        failOldest(): CallResult {
            return rejectCall(oldestOpenCall());
        },
        /** Commits the oldest open call, then fails it: the browser never sees the commit. */
        failOldestAfterCommit(): CallResult {
            const open = oldestOpenCall();
            try {
                commit(open.call);
            } catch (error) {
                if (!(error instanceof MissingAnnotationError)) throw error;
            }
            return rejectCall(open);
        }
    };
}

export type FakeServer = ReturnType<typeof createFakeServer>;

/**
 * A cache of the server's annotations with at most one load in flight. `reload` cancels the load
 * in flight, as the cache contract says, so a load that started before it never lands.
 */
export function createLoadingCache(server: FakeServer) {
    const listeners = new Set<() => void>();
    let loaded: AnnotationView[] = [];
    /** The server's annotations when the load in flight started; null when none is in flight. */
    let inFlight: AnnotationView[] | null = null;

    function startLoad(): void {
        inFlight = server.annotations();
    }

    function emit(annotations: AnnotationView[]): void {
        inFlight = null;
        loaded = annotations;
        for (const listener of [...listeners]) listener();
    }

    const cache: AnnotationsCache = {
        annotations: () => loaded,
        reload: startLoad,
        isLoading: () => inFlight !== null,
        onLoaded(listener) {
            listeners.add(listener);
            return () => listeners.delete(listener);
        }
    };

    return {
        cache,
        /** A load that another caller starts, such as a window focus. Joins the load in flight. */
        startExternalLoad(): void {
            if (inFlight === null) startLoad();
        },
        /** Lands the load in flight with the data from when it started: an older list. */
        completeLoadWithStartData(): void {
            if (inFlight !== null) emit(inFlight);
        },
        /** Lands the load in flight with the server's data now. */
        completeLoadWithNewestData(): void {
            if (inFlight !== null) emit(server.annotations());
        },
        failLoad(): void {
            inFlight = null;
        },
        /** Lands a load of the server's annotations now. */
        emitServerLoad(): void {
            emit(server.annotations());
        }
    };
}

export type LoadingCache = ReturnType<typeof createLoadingCache>;

function labelOf(origin: AnnotationOrigin): string {
    if (origin.kind === 'new') return origin.labelName;
    return origin.annotation.annotation_label.annotation_label_name ?? '';
}

export function setIndices(bits: string): number[] {
    return [...bits].flatMap((bit, index) => (bit === '1' ? [index] : []));
}

export function bitsOf(pixels: PixelMask | null): string {
    return pixels === null ? '' : pixels.join('');
}
