import type { AnnotationView } from '$lib/api/lightly_studio_local';
import type { EditRequestOptions } from '$lib/hooks';
import {
    decodeRLEToBinaryMask,
    encodeBinaryMaskToRLE
} from '$lib/components/SampleAnnotation/utils';
import { createMaskEditStore, type MaskEditStore, type StrokeInput } from '../createMaskEditStore';
import type { AnnotationsCache, EncodedMask, MaskEditApi, PixelMask } from '../types';

export const SIZE = { width: 4, height: 1 };

export const maskFromBits = (bits: string): PixelMask => Uint8Array.from(bits, Number);

const bitsFromRle = (rle: number[]): string =>
    Array.from(decodeRLEToBinaryMask(rle, SIZE.width, SIZE.height)).join('');

export const flushPromises = () => new Promise<void>((resolve) => setTimeout(resolve, 0));

export function segmentation(id: string, bits: string, labelName = 'cat'): AnnotationView {
    return {
        parent_sample_id: 'sample',
        sample_id: id,
        annotation_collection_id: 'collection',
        annotation_type: 'segmentation_mask',
        annotation_label: { annotation_label_name: labelName },
        created_at: new Date(0),
        segmentation_details: {
            x: 0,
            y: 0,
            width: SIZE.width,
            height: SIZE.height,
            segmentation_mask: encodeBinaryMaskToRLE(maskFromBits(bits))
        }
    };
}

export interface ApiCall {
    kind: 'create' | 'update' | 'remove';
    id: string | null;
    /** The sent mask as bits; null for a remove. */
    bits: string | null;
    options: EditRequestOptions;
    resolve: (value?: unknown) => void;
    reject: (error: unknown) => void;
    isSettled: boolean;
}

export function createFakeApi() {
    const calls: ApiCall[] = [];

    function record<T>(call: Omit<ApiCall, 'resolve' | 'reject' | 'isSettled'>): Promise<T> {
        return new Promise<T>((resolve, reject) => {
            calls.push({
                ...call,
                resolve: (value) => resolve(value as T),
                reject,
                isSettled: false
            });
        });
    }

    function oldestOpenCall(): ApiCall {
        const call = calls.find((candidate) => !candidate.isSettled);
        if (call === undefined) throw new Error('No open API call');
        call.isSettled = true;
        return call;
    }

    const api: MaskEditApi = {
        create: (_origin, mask: EncodedMask, options) =>
            record({ kind: 'create', id: null, bits: bitsFromRle(mask.rle), options }),
        update: (id, mask, options) =>
            record({ kind: 'update', id, bits: bitsFromRle(mask.rle), options }),
        remove: (id, _annotationType, options) =>
            record({ kind: 'remove', id, bits: null, options })
    };

    return {
        api,
        calls,
        async respond(value?: unknown) {
            oldestOpenCall().resolve(value);
            await flushPromises();
        },
        async fail(error: unknown) {
            oldestOpenCall().reject(error);
            await flushPromises();
        }
    };
}

export interface FakeCache {
    /** What `cache.annotations()` returns. */
    annotations: AnnotationView[];
    /** What `cache.isLoading()` returns. */
    loading: boolean;
    reloads: number;
    emitLoaded(): void;
    cache: AnnotationsCache;
}

export function createFakeCache(): FakeCache {
    const listeners = new Set<() => void>();
    const fake: FakeCache = {
        annotations: [],
        loading: false,
        reloads: 0,
        emitLoaded() {
            for (const listener of listeners) listener();
        },
        cache: {
            annotations: () => fake.annotations,
            reload: () => {
                fake.reloads += 1;
            },
            isLoading: () => fake.loading,
            onLoaded: (listener: () => void) => {
                listeners.add(listener);
                return () => listeners.delete(listener);
            }
        }
    };
    return fake;
}

let latestStore: MaskEditStore | null = null;

export function createTestStore(cached: AnnotationView[] = []) {
    const api = createFakeApi();
    const cache = createFakeCache();
    const store = createMaskEditStore({ size: SIZE, api: api.api, cache: cache.cache });
    cache.annotations = cached;
    cache.emitLoaded();
    latestStore = store;
    return { store, api, cache };
}

/** Begins the stroke on the store of the latest `createTestStore` call. */
function strokeStart(): number {
    if (latestStore === null) throw new Error('Call createTestStore first');
    return latestStore.beginStroke();
}

function strokeInput(targetId: string, stroke: StrokeInput['stroke']): StrokeInput {
    return {
        stroke,
        start: strokeStart(),
        targetId,
        lockedIds: new Set(),
        trimsOthers: true
    };
}

export const brush = (targetId: string, bits: string): StrokeInput =>
    strokeInput(targetId, { tool: 'brush', mode: 'add', pixels: maskFromBits(bits) });

export const eraser = (targetId: string, bits: string): StrokeInput =>
    strokeInput(targetId, { tool: 'eraser', mode: 'remove', pixels: maskFromBits(bits) });

export const slic = (targetId: string, mode: 'add' | 'remove', bits: string): StrokeInput =>
    strokeInput(targetId, { tool: 'slic', mode, pixels: maskFromBits(bits) });
