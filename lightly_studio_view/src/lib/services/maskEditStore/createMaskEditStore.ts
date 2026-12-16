import { get, readonly, writable, type Readable } from 'svelte/store';
import { toast } from 'svelte-sonner';
import { AnnotationType, type AnnotationView } from '$lib/api/lightly_studio_local';
import {
    computeBoundingBoxFromMask,
    decodeRLEToBinaryMask,
    encodeBinaryMaskToRLE
} from '$lib/components/SampleAnnotation/utils';
import { HISTORY_REQUEST } from '$lib/hooks';
import { applyStroke } from './applyStroke';
import { createRequestQueue } from './createRequestQueue';
import { orderMaskChanges } from './orderMaskChanges';
import type {
    AnnotationOrigin,
    AnnotationsCache,
    EncodedMask,
    MaskEdit,
    MaskEditApi,
    MaskEdits,
    MaskStroke,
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

export interface StrokeInput {
    stroke: MaskStroke;
    /** What `beginStroke` returned at pointer down. */
    start: StrokeStart;
    /** The open stroke this hands over, if any. `stroke` closes it; when it is already closed,
     *  `stroke` sends nothing and returns `none`. */
    open?: OpenStroke;
    lockedIds: ReadonlySet<string>;
    trimsOthers: boolean;
    targetId: string;
}

export type StrokeOutcome =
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
    /** Refuses strokes. Queued requests still go out. */
    destroy(): void;
}

interface CreateMaskEditStoreParams {
    size: { width: number; height: number };
    api: MaskEditApi;
    cache: AnnotationsCache;
}

type MaskRequest =
    | { kind: 'update'; annotationId: string; mask: EncodedMask }
    | { kind: 'remove'; annotationId: string };

interface EditableAnnotation {
    mask: PixelMask;
    origin: AnnotationOrigin;
}

const NONE: StrokeOutcome = { kind: 'none' };
const INVALID_MASK_MESSAGE = 'Invalid segmentation mask';
const SAVE_FAILED_MESSAGE = 'Failed to save the segmentation mask. Please try again.';
/** Stroke starts only matter for creates, which the store doesn't send yet. */
const STROKE_START: StrokeStart = 0;

export function createMaskEditStore({
    size,
    api,
    cache
}: CreateMaskEditStoreParams): MaskEditStore {
    const edits = writable<Map<string, MaskEdit>>(new Map());
    const isBusy = writable(false);
    const decodedCachedMasks = new WeakMap<number[], PixelMask>();
    const queue = createRequestQueue<MaskRequest>({
        send: sendRequest,
        onFailure: () => toast.error(SAVE_FAILED_MESSAGE),
        onEmpty: refreshBusy
    });
    let idleWaiters: (() => void)[] = [];
    let openStrokeCount = 0;
    let isDestroyed = false;

    function sendRequest(request: MaskRequest): Promise<void> {
        if (request.kind === 'update') {
            return api.update(request.annotationId, request.mask, HISTORY_REQUEST);
        }
        return api.remove(request.annotationId, AnnotationType.SEGMENTATION_MASK, HISTORY_REQUEST);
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

    function whenIdle(): Promise<void> {
        if (isIdle()) return Promise.resolve();
        return new Promise((resolve) => idleWaiters.push(resolve));
    }

    function segmentationAnnotations(): AnnotationView[] {
        return cache
            .annotations()
            .filter(
                (annotation) => annotation.annotation_type === AnnotationType.SEGMENTATION_MASK
            );
    }

    function decodedCachedMask(annotation: AnnotationView): PixelMask | null {
        const rle = annotation.segmentation_details?.segmentation_mask;
        if (!rle) return null;
        let mask = decodedCachedMasks.get(rle);
        if (mask === undefined) {
            mask = decodeRLEToBinaryMask(rle, size.width, size.height);
            decodedCachedMasks.set(rle, mask);
        }
        return mask;
    }

    function currentMask(annotationId: string): PixelMask | null {
        const edit = get(edits).get(annotationId);
        if (edit !== undefined) return edit.kind === 'mask' ? edit.pixels : null;
        const annotation = segmentationAnnotations().find(
            (candidate) => candidate.sample_id === annotationId
        );
        return annotation === undefined ? null : decodedCachedMask(annotation);
    }

    /** Each segmentation annotation that has a current mask, with its mask and origin. */
    function editableAnnotations(): Map<string, EditableAnnotation> {
        const editable = new Map<string, EditableAnnotation>();
        for (const annotation of segmentationAnnotations()) {
            const mask = decodedCachedMask(annotation);
            if (mask !== null) {
                editable.set(annotation.sample_id, {
                    mask,
                    origin: { kind: 'existing', annotation }
                });
            }
        }
        for (const [id, edit] of get(edits)) {
            if (edit.kind === 'mask') editable.set(id, { mask: edit.pixels, origin: edit.origin });
            else editable.delete(id);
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
        editable: Map<string, EditableAnnotation>
    ): [string, MaskEdit][] {
        const changes = [...after].map(([id, mask]) => ({
            id,
            before: editable.get(id)?.mask ?? null,
            after: mask
        }));
        return orderMaskChanges(changes).map((change) => [
            change.id,
            toEdit(change.after, originOf(editable, change.id))
        ]);
    }

    /** Writes the edits into `edits` and queues one request for each, in the given order. */
    function queueEdits(orderedEdits: [string, MaskEdit][]): void {
        edits.set(new Map([...get(edits), ...orderedEdits]));
        queue.push(orderedEdits.map(([id, edit]) => toRequest(id, edit)));
        refreshBusy();
    }

    function applyAndQueue(input: StrokeInput): StrokeOutcome {
        const editable = editableAnnotations();
        const result = applyStroke({
            stroke: input.stroke,
            target: { id: input.targetId, isNew: false },
            masks: new Map([...editable].map(([id, { mask }]) => [id, mask])),
            lockedIds: input.lockedIds,
            trimsOthers: input.trimsOthers
        });
        if (result.kind === 'none') return NONE;
        if (result.kind === 'invalid') {
            toast.error(INVALID_MASK_MESSAGE);
            return result;
        }

        queueEdits(toOrderedEdits(result.after, editable));
        const isTargetDeleted = result.after.get(input.targetId) === null;
        return { kind: isTargetDeleted ? 'deleted' : 'applied', annotationId: input.targetId };
    }

    function strokeOutcome(input: StrokeInput): StrokeOutcome {
        if (input.open?.isClosed) return NONE;
        if (isDestroyed) return { kind: 'refused' };
        return applyAndQueue(input);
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
        beginStroke: () => STROKE_START,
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
        }
    };
}

function originOf(
    editable: Map<string, EditableAnnotation>,
    annotationId: string
): AnnotationOrigin {
    const annotation = editable.get(annotationId);
    // applyStroke changes only annotations that it got a mask for.
    if (annotation === undefined) throw new Error(`No current mask for ${annotationId}`);
    return annotation.origin;
}

function toRequest(annotationId: string, edit: MaskEdit): MaskRequest {
    if (edit.kind === 'deleted') return { kind: 'remove', annotationId };
    return { kind: 'update', annotationId, mask: edit.encoded };
}
