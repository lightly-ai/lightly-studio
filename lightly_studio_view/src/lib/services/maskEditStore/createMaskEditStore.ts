import { get, readonly, writable, type Readable } from 'svelte/store';
import { toast } from 'svelte-sonner';
import { AnnotationType, type CreateAnnotationResponse } from '$lib/api/lightly_studio_local';
import {
    computeBoundingBoxFromMask,
    encodeBinaryMaskToRLE
} from '$lib/components/SampleAnnotation/utils';
import { HISTORY_REQUEST } from '$lib/hooks';
import { annotationIds, createAnnotationIdMap } from '$lib/services/annotationIdMap';
import { applyStroke } from './applyStroke';
import { createCachedMasks, type EditableAnnotation } from './createCachedMasks';
import { createRequestQueue } from './createRequestQueue';
import { createStrokeHistory } from './createStrokeHistory';
import { toStrokeRequest, type MaskRequest, type MaskRequestCall } from './maskRequests';
import { orderMaskChanges } from './orderMaskChanges';
import { createPendingCreates, newPlaceholderId } from './pendingCreates';
import { toStrokeChanges } from './strokeHistoryEntry';
import type {
    AnnotationOrigin,
    AnnotationsCache,
    MaskEdit,
    MaskEditApi,
    MaskEdits,
    MaskStroke,
    NewAnnotation,
    PixelMask
} from './types';

/** Opaque; from `beginStroke`. */
export type StrokeStart = number;

/** A stroke that has ended but waits for its class. The store is busy until it closes. */
export interface OpenStroke {
    /** Ends the wait: the tool cancelled or unmounted. Safe to call twice. */
    close(): void;
    readonly isClosed: boolean;
}

interface StrokeInputBase {
    stroke: MaskStroke;
    /** What `beginStroke` returned at pointer down. */
    start: StrokeStart;
    /** The open stroke this hands over, if any. `stroke` closes it; when it is already closed,
     *  `stroke` sends nothing and returns `none`. */
    open?: OpenStroke;
    lockedIds: ReadonlySet<string>;
    trimsOthers: boolean;
}

export type StrokeInput = StrokeInputBase &
    (
        | { targetId: string }
        /** No annotation is selected, so the stroke creates one or joins a create. */
        | { targetId: null; newAnnotation: NewAnnotation }
    );

export type StrokeOutcome =
    /** A placeholder ID for a create. */
    | { kind: 'applied'; annotationId: string }
    | { kind: 'deleted'; annotationId: string }
    | { kind: 'none' }
    | { kind: 'invalid' }
    | { kind: 'refused' };

export interface MaskEditStore {
    edits: Readable<MaskEdits>;
    /** True while a stroke is open or a request is queued or in flight. */
    isBusy: Readable<boolean>;
    /** Resolves once the store is idle: no open stroke and an empty request queue, also counting
     *  strokes and requests added while it waits; at once when it is idle. */
    whenIdle(): Promise<void>;
    /** The pixel mask in `edits`, else the cached mask from `cache.annotations()` decoded; null when deleted or absent. */
    currentMask(annotationId: string): PixelMask | null;
    /** Called by a tool at pointer down. */
    beginStroke(): StrokeStart;
    /** Called by a tool at pointer up when the hand-over waits for the class list or the picker. */
    openStroke(): OpenStroke;
    stroke(input: StrokeInput): StrokeOutcome;
    /** Refuses strokes and undo. Queued requests still go out. */
    destroy(): void;
}

interface CreateMaskEditStoreParams {
    size: { width: number; height: number };
    parentSampleId: string;
    api: MaskEditApi;
    cache: AnnotationsCache;
    /**
     * Called when a create returns, unless the store is destroyed or the annotation deleted. Must
     * not throw: it runs inside the request, so a throw turns a saved create into a failed request.
     */
    onCreated: (placeholderId: string, annotation: CreateAnnotationResponse) => void;
}

/** The annotation that a stroke paints. `newOrigin` is set when the stroke creates it. */
interface StrokeTarget {
    id: string;
    newOrigin: Extract<AnnotationOrigin, { kind: 'new' }> | null;
}

const NONE: StrokeOutcome = { kind: 'none' };
const REFUSED: StrokeOutcome = { kind: 'refused' };
const INVALID_MASK_MESSAGE = 'Invalid segmentation mask';
const SAVE_FAILED_MESSAGE = 'Failed to save the segmentation mask. Please try again.';

export function createMaskEditStore({
    size,
    parentSampleId,
    api,
    cache,
    onCreated
}: CreateMaskEditStoreParams): MaskEditStore {
    const edits = writable<Map<string, MaskEdit>>(new Map());
    const isBusy = writable(false);
    const queue = createRequestQueue<MaskRequest>({
        send: sendRequest,
        onFailure: handleFailure,
        onEmpty: handleQueueEmpty
    });
    /** The new ID of each annotation that this store created or re-created: a placeholder whose
     *  create returned, or an annotation that an undo re-created. */
    const ownIds = createAnnotationIdMap();
    const cachedMasks = createCachedMasks({
        cache,
        size,
        isReplaced: (annotationId) => ownIds.resolve(annotationId) !== annotationId
    });
    const pendingCreates = createPendingCreates();
    let idleWaiters: (() => void)[] = [];
    let openStrokeCount = 0;
    let isDestroyed = false;
    /** False until the first load after the creation reload: the cache may predate the saves of
     *  the previous store. */
    let isLoaded = false;
    /** True from the moment the queue becomes empty until a load or a new edit. */
    let isAwaitingLoad = false;
    const history = createStrokeHistory({
        size,
        resolveId,
        currentMask,
        queueEdits,
        acceptsUndo: () => isLoaded && !isDestroyed
    });
    const unsubscribeLoaded = cache.onLoaded(handleLoaded);
    // Cancels the loads that started earlier, so the first load after it has the previous saves.
    cache.reload();

    async function sendRequest(request: MaskRequest): Promise<void> {
        await callApi(request);
        request.historyStep?.resolve();
    }

    async function callApi(request: MaskRequestCall): Promise<void> {
        if (request.kind === 'update') {
            return api.update(resolveId(request.annotationId), request.mask, HISTORY_REQUEST);
        }
        if (request.kind === 'remove') {
            const annotationId = resolveId(request.annotationId);
            return api.remove(annotationId, AnnotationType.SEGMENTATION_MASK, HISTORY_REQUEST);
        }
        const created = await api.create(request.origin, request.mask, HISTORY_REQUEST);
        if (request.kind === 'create') handleCreated(request.annotationId, created);
        else renameAnnotation(resolveId(request.annotationId), created.sample_id);
    }

    /** The current ID: a placeholder follows its create, and other undo entries can re-create an
     *  annotation with a new ID. */
    function resolveId(annotationId: string): string {
        return annotationIds.resolve(ownIds.resolve(annotationId));
    }

    function handleCreated(placeholderId: string, created: CreateAnnotationResponse): void {
        const annotationId = created.sample_id;
        pendingCreates.markReturned(placeholderId, annotationId);
        renameAnnotation(placeholderId, annotationId);
        // A late create must not move the selection.
        const isDeleted = get(edits).get(annotationId)?.kind === 'deleted';
        if (!isDestroyed && !isDeleted) onCreated(placeholderId, created);
    }

    function renameAnnotation(previousId: string, annotationId: string): void {
        ownIds.replace(previousId, annotationId);
        annotationIds.replace(previousId, annotationId);
        edits.set(withRenamedKey(get(edits), previousId, annotationId));
    }

    function handleFailure(request: MaskRequest, error: unknown): void {
        if (request.kind === 'create') pendingCreates.remove(request.annotationId);
        // An undo or a redo reports the failure through the promise of its callback.
        if (request.historyStep === null) toast.error(SAVE_FAILED_MESSAGE);
        else request.historyStep.reject(error);
    }

    function isIdle(): boolean {
        return openStrokeCount === 0 && queue.isEmpty();
    }

    function refreshBusy(): void {
        const idle = isIdle();
        if (idle) {
            // Before `isBusy.set`, so a subscriber that throws can't leave a waiter unresolved.
            const waiters = idleWaiters;
            idleWaiters = [];
            for (const resolve of waiters) resolve();
        }
        isBusy.set(!idle);
    }

    function handleQueueEmpty(): void {
        isAwaitingLoad = true;
        cache.reload();
        refreshBusy();
    }

    /** A load that started after the queue became empty has every save, so the edits can go. */
    function handleLoaded(): void {
        isLoaded = true;
        if (!isAwaitingLoad || !queue.isEmpty()) return;
        isAwaitingLoad = false;
        edits.set(new Map());
    }

    function whenIdle(): Promise<void> {
        if (isIdle()) return Promise.resolve();
        return new Promise((resolve) => idleWaiters.push(resolve));
    }

    function currentMask(annotationId: string): PixelMask | null {
        const edit = get(edits).get(annotationId);
        if (edit !== undefined) return edit.kind === 'mask' ? edit.pixels : null;
        return cachedMasks.mask(annotationId);
    }

    /** Each segmentation annotation that has a current mask, with its mask, encoding and origin. */
    function editableAnnotations(): Map<string, EditableAnnotation> {
        const editable = cachedMasks.editable();
        for (const [id, edit] of get(edits)) {
            if (edit.kind === 'deleted') {
                editable.delete(id);
                continue;
            }
            editable.set(id, { mask: edit.pixels, encoded: edit.encoded, origin: edit.origin });
        }
        return editable;
    }

    function toEdit(mask: PixelMask | null, origin: AnnotationOrigin): MaskEdit {
        if (mask === null) return { kind: 'deleted', origin };
        const encoded = {
            rle: encodeBinaryMaskToRLE(mask),
            boundingBox: computeBoundingBoxFromMask(mask, size.width, size.height)
        };
        return { kind: 'mask', pixels: mask, encoded, origin };
    }

    /** The edit of each changed annotation, in the safe order. */
    function toOrderedEdits(
        after: Map<string, PixelMask | null>,
        editable: Map<string, EditableAnnotation>,
        target: StrokeTarget
    ): [string, MaskEdit][] {
        const changes = [...after].map(([id, mask]) => ({
            id,
            before: editable.get(id)?.mask ?? null,
            after: mask
        }));
        return orderMaskChanges(changes).map((change) => [
            change.id,
            toEdit(change.after, originOf(editable, target, change.id))
        ]);
    }

    /** Writes the edits into `edits` and queues the requests. */
    function queueEdits(orderedEdits: [string, MaskEdit][], requests: MaskRequest[]): void {
        isAwaitingLoad = false;
        edits.set(new Map([...get(edits), ...orderedEdits]));
        for (const [id, edit] of orderedEdits) {
            if (edit.kind === 'deleted') pendingCreates.remove(id);
        }
        queue.push(requests);
        refreshBusy();
    }

    /** Queues one request for each edit, in the given order. A new target gets a create. */
    function queueStrokeEdits(orderedEdits: [string, MaskEdit][], target: StrokeTarget): void {
        const createdId = target.newOrigin === null ? null : target.id;
        queueEdits(
            orderedEdits,
            orderedEdits.map(([id, edit]) => toStrokeRequest(id, edit, createdId))
        );
        if (target.newOrigin !== null) pendingCreates.add(target.newOrigin, target.id);
    }

    /** The selected annotation, else the create that the stroke joins, else a new annotation. */
    function strokeTarget(input: StrokeInput): StrokeTarget {
        if (input.targetId !== null) return { id: input.targetId, newOrigin: null };
        const joinedId = pendingCreates.joinableId(input.newAnnotation, input.start);
        if (joinedId !== null) return { id: joinedId, newOrigin: null };
        return {
            id: newPlaceholderId(),
            newOrigin: { kind: 'new', parentSampleId, ...input.newAnnotation }
        };
    }

    function applyAndQueue(input: StrokeInput): StrokeOutcome {
        const target = strokeTarget(input);
        const editable = editableAnnotations();
        const result = applyStroke({
            stroke: input.stroke,
            target: { id: target.id, isNew: target.newOrigin !== null },
            masks: new Map([...editable].map(([id, { mask }]) => [id, mask])),
            lockedIds: input.lockedIds,
            trimsOthers: input.trimsOthers
        });
        if (result.kind === 'none') return NONE;
        if (result.kind === 'invalid') {
            toast.error(INVALID_MASK_MESSAGE);
            return result;
        }

        const orderedEdits = toOrderedEdits(result.after, editable, target);
        queueStrokeEdits(orderedEdits, target);
        history.addEntry(toStrokeChanges(orderedEdits, editable));
        const isTargetDeleted = result.after.get(target.id) === null;
        return { kind: isTargetDeleted ? 'deleted' : 'applied', annotationId: target.id };
    }

    function strokeOutcome(input: StrokeInput): StrokeOutcome {
        if (input.open?.isClosed) return NONE;
        if (isDestroyed) return REFUSED;
        if (!isLoaded) return refuseUntilLoaded();
        return applyAndQueue(input);
    }

    /** Reloads unless a load is in flight, so a failed load doesn't refuse strokes for good. */
    function refuseUntilLoaded(): StrokeOutcome {
        if (!cache.isLoading()) cache.reload();
        return REFUSED;
    }

    function openStroke(): OpenStroke {
        let isClosed = false;
        openStrokeCount += 1;
        refreshBusy();
        return {
            close() {
                if (isClosed) return;
                isClosed = true;
                openStrokeCount -= 1;
                refreshBusy();
            },
            get isClosed() {
                return isClosed;
            }
        };
    }

    return {
        edits: readonly(edits),
        isBusy: readonly(isBusy),
        whenIdle,
        currentMask,
        beginStroke: () => pendingCreates.returnCount(),
        openStroke,
        stroke(input) {
            try {
                return strokeOutcome(input);
            } finally {
                // Close only after the requests are queued, so the store doesn't turn idle between.
                input.open?.close();
            }
        },
        destroy() {
            isDestroyed = true;
            unsubscribeLoaded();
        }
    };
}

function originOf(
    editable: Map<string, EditableAnnotation>,
    target: StrokeTarget,
    annotationId: string
): AnnotationOrigin {
    if (annotationId === target.id && target.newOrigin !== null) return target.newOrigin;
    const annotation = editable.get(annotationId);
    // applyStroke changes only annotations that it got a mask for.
    if (annotation === undefined) throw new Error(`No current mask for ${annotationId}`);
    return annotation.origin;
}

/** Keeps the entry order, so `edits` keeps its order too. */
function withRenamedKey<T>(map: Map<string, T>, oldKey: string, newKey: string): Map<string, T> {
    return new Map([...map].map(([key, value]) => [key === oldKey ? newKey : key, value]));
}
