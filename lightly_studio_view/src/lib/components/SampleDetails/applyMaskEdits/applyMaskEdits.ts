import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import type {
    AnnotationOrigin,
    EncodedMask,
    MaskEdits
} from '#lib/services/maskEditStore/index.ts';

export interface PendingMask {
    id: string;
    labelName: string;
    rle: number[];
}

/** Cached annotations with the store's masks; deleted ones left out. Never adds an annotation. */
export function applyMaskEdits(annotations: AnnotationView[], edits: MaskEdits): AnnotationView[] {
    if (edits.size === 0) return annotations;
    return annotations.flatMap((annotation) => {
        const edit = edits.get(annotation.sample_id);
        if (edit === undefined) return [annotation];
        if (edit.kind === 'deleted') return [];
        return [withMask(annotation, edit.encoded)];
    });
}

/** The masks of annotations the store created that the cache doesn't have yet. */
export function listPendingMasks(annotations: AnnotationView[], edits: MaskEdits): PendingMask[] {
    const cachedIds = new Set(annotations.map((annotation) => annotation.sample_id));
    return [...edits].flatMap(([id, edit]) => {
        if (edit.kind === 'deleted' || cachedIds.has(id)) return [];
        return [{ id, labelName: labelNameOf(edit.origin), rle: edit.encoded.rle }];
    });
}

/** Writes the mask where the reload puts it, so an equal reload keeps the same object. */
function withMask(annotation: AnnotationView, { rle, boundingBox }: EncodedMask): AnnotationView {
    // An emptied mask has no box; the server keeps the old one.
    const box = boundingBox ?? annotation.segmentation_details;
    // The store edits only annotations whose cached mask has details, so a box is always found.
    if (!box) return annotation;
    const { x, y, width, height } = box;
    return {
        ...annotation,
        segmentation_details: { x, y, width, height, segmentation_mask: rle }
    };
}

function labelNameOf(origin: AnnotationOrigin): string {
    if (origin.kind === 'new') return origin.labelName;
    return origin.annotation.annotation_label.annotation_label_name;
}
