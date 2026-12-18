import type {
    AnnotationView,
    CreateAnnotationResponse
} from '#lib/api/lightly_studio_local/index.ts';
import type { EditRequestOptions } from '#lib/hooks/index.ts';
import type { BoundingBox } from '#lib/types.ts';

/** One byte per pixel, width * height, 1 = set. */
export type PixelMask = Uint8Array;

export interface EncodedMask {
    rle: number[];
    boundingBox: BoundingBox | null;
}

export type MaskStroke =
    | { tool: 'brush'; mode: 'add'; pixels: PixelMask }
    | { tool: 'eraser'; mode: 'remove'; pixels: PixelMask }
    | { tool: 'slic'; mode: 'add' | 'remove'; pixels: PixelMask };

export type AnnotationOrigin =
    | { kind: 'new'; parentSampleId: string; labelName: string; annotationSource: string | null }
    | { kind: 'existing'; annotation: AnnotationView };

/** The class and annotation source of an annotation that a stroke creates. */
export type NewAnnotation = Pick<
    Extract<AnnotationOrigin, { kind: 'new' }>,
    'labelName' | 'annotationSource'
>;

export type MaskEdit =
    | { kind: 'mask'; pixels: PixelMask; encoded: EncodedMask; origin: AnnotationOrigin }
    /** `origin` is null for a card delete: the store may not know the annotation. */
    | { kind: 'deleted'; origin: AnnotationOrigin | null };

/** The edit of a stroke, which always knows the origin, so its undo can re-create the annotation. */
export type StrokeEdit = MaskEdit & { origin: AnnotationOrigin };

export type MaskEdits = ReadonlyMap<string, MaskEdit>;

/** The server calls of one store, bound to its sample's collection and dataset. */
export interface MaskEditApi {
    /** Waits for the class list and creates a missing class. Rejects with AnnotationClassNotAvailableError when it can't. */
    create(
        origin: AnnotationOrigin,
        mask: EncodedMask,
        options: EditRequestOptions
    ): Promise<CreateAnnotationResponse>;
    /** Rejects when the annotation is gone (the server answers 400); the store takes the failure path. */
    update(annotationId: string, mask: EncodedMask, options: EditRequestOptions): Promise<void>;
    remove(
        annotationId: string,
        annotationType: string,
        options: EditRequestOptions
    ): Promise<void>;
}

/** The store's only input from the server: one query of the sample's annotations. */
export interface AnnotationsCache {
    /** The query's annotations in the cache now; empty while it has no data. Read on each use, never kept. */
    annotations(): AnnotationView[];
    /** Reloads the sample's annotations. Cancels a load in flight, also a first one without data,
     *  and works when no component observes the query. */
    reload(): void;
    /** True while a load of the sample's query is in flight. */
    isLoading(): boolean;
    /** Calls `listener` after each successful load; `annotations()` returns its data by then. Returns the unsubscribe function. */
    onLoaded(listener: () => void): () => void;
}
