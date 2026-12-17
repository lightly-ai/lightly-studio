import { vi } from 'vitest';
import type { AnnotationView, CreateAnnotationResponse } from '$lib/api/lightly_studio_local';
import type { EditRequestOptions } from '$lib/hooks';
import {
    decodeRLEToBinaryMask,
    encodeBinaryMaskToRLE
} from '$lib/components/SampleAnnotation/utils';
import { createMaskEditStore, type MaskEditStore, type StrokeInput } from '../createMaskEditStore';
import type {
    AnnotationOrigin,
    AnnotationsCache,
    EncodedMask,
    MaskEditApi,
    PixelMask
} from '../types';

export const SIZE = { width: 4, height: 1 };
export const PARENT_SAMPLE_ID = 'sample';

export const maskFromBits = (bits: string): PixelMask => Uint8Array.from(bits, Number);

/** The bits of a mask one row high; `width` is its length. */
export const bitsFromRle = (rle: number[], width = SIZE.width): string =>
    Array.from(decodeRLEToBinaryMask(rle, width, SIZE.height)).join('');

export const flushPromises = () => new Promise<void>((resolve) => setTimeout(resolve, 0));

/** A segmentation annotation one row high, as wide as `bits`. */
export function segmentation(id: string, bits: string, labelName = 'cat'): AnnotationView {
    return {
        parent_sample_id: PARENT_SAMPLE_ID,
        sample_id: id,
        annotation_collection_id: 'collection',
        annotation_type: 'segmentation_mask',
        annotation_label: { annotation_label_name: labelName },
        created_at: new Date(0),
        segmentation_details: {
            x: 0,
            y: 0,
            width: bits.length,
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
    /** The origin of a create; null otherwise. */
    origin: AnnotationOrigin | null;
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
        create: (origin, mask: EncodedMask, options) =>
            record({ kind: 'create', id: null, bits: bitsFromRle(mask.rle), origin, options }),
        update: (id, mask, options) =>
            record({ kind: 'update', id, bits: bitsFromRle(mask.rle), origin: null, options }),
        remove: (id, _annotationType, options) =>
            record({ kind: 'remove', id, bits: null, origin: null, options })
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

/** A store whose first load has not arrived yet. */
export function createUnloadedTestStore() {
    const api = createFakeApi();
    const cache = createFakeCache();
    const onCreated =
        vi.fn<(placeholderId: string, annotation: CreateAnnotationResponse) => void>();
    const store = createMaskEditStore({
        size: SIZE,
        parentSampleId: PARENT_SAMPLE_ID,
        api: api.api,
        cache: cache.cache,
        onCreated
    });
    return { store, api, cache, onCreated, ...createStrokeBuilders(store) };
}

/** A store after its first load, which brought `cached`. */
export function createTestStore(cached: AnnotationView[] = []) {
    const testStore = createUnloadedTestStore();
    testStore.cache.annotations = cached;
    testStore.cache.emitLoaded();
    return testStore;
}

type NewAnnotationStrokeInput = Extract<StrokeInput, { targetId: null }>;

/** Builds stroke inputs that begin on `store`, without locks and with trimming. */
function createStrokeBuilders(store: MaskEditStore) {
    const strokeInput = (targetId: string, stroke: StrokeInput['stroke']): StrokeInput => ({
        stroke,
        start: store.beginStroke(),
        targetId,
        lockedIds: new Set(),
        trimsOthers: true
    });
    return {
        /** A brush stroke without a selected annotation, in the class `labelName`. */
        newStroke: (
            bits: string,
            labelName: string,
            start = store.beginStroke()
        ): NewAnnotationStrokeInput => ({
            stroke: { tool: 'brush', mode: 'add', pixels: maskFromBits(bits) },
            start,
            targetId: null,
            newAnnotation: { labelName, annotationSource: null },
            lockedIds: new Set(),
            trimsOthers: true
        }),
        brush: (targetId: string, bits: string) =>
            strokeInput(targetId, { tool: 'brush', mode: 'add', pixels: maskFromBits(bits) }),
        eraser: (targetId: string, bits: string) =>
            strokeInput(targetId, { tool: 'eraser', mode: 'remove', pixels: maskFromBits(bits) }),
        slic: (targetId: string, mode: 'add' | 'remove', bits: string) =>
            strokeInput(targetId, { tool: 'slic', mode, pixels: maskFromBits(bits) })
    };
}
