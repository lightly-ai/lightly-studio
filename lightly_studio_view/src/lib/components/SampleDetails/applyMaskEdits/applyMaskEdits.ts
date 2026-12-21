import type { AnnotationView } from '$lib/api/lightly_studio_local';
import type { AnnotationOrigin, EncodedMask, MaskEdits } from '$lib/services/maskEditStore';
import type { BoundingBox } from '$lib/types';

export interface PendingMask {
    id: string;
    labelName: string;
    /** The annotation source, or null when its ID is not known yet. */
    collectionId: string | null;
    rle: number[];
}

// A mask edit is never empty, so it always has a bounding box; this keeps the type total.
const NO_BOUNDING_BOX: BoundingBox = { x: 0, y: 0, width: 0, height: 0 };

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

/**
 * The masks of annotations the store created that the cache doesn't have yet.
 * `collectionIdToName` names the annotation sources, to find the source of a new annotation.
 */
export function listPendingMasks(
    annotations: AnnotationView[],
    edits: MaskEdits,
    collectionIdToName: Record<string, string>
): PendingMask[] {
    const cachedIds = new Set(annotations.map((annotation) => annotation.sample_id));
    return [...edits].flatMap(([id, edit]) => {
        if (edit.kind === 'deleted' || cachedIds.has(id)) return [];
        const { labelName, collectionId } = describeOrigin(edit.origin, collectionIdToName);
        return [{ id, labelName, collectionId, rle: edit.encoded.rle }];
    });
}

/** Writes the mask where the reload puts it, so an equal reload keeps the same object. */
function withMask(annotation: AnnotationView, { rle, boundingBox }: EncodedMask): AnnotationView {
    return {
        ...annotation,
        segmentation_details: {
            ...annotation.segmentation_details,
            ...(boundingBox ?? NO_BOUNDING_BOX),
            segmentation_mask: rle
        }
    };
}

function describeOrigin(
    origin: AnnotationOrigin,
    collectionIdToName: Record<string, string>
): Pick<PendingMask, 'labelName' | 'collectionId'> {
    if (origin.kind === 'existing') {
        return {
            labelName: origin.annotation.annotation_label.annotation_label_name,
            collectionId: origin.annotation.annotation_collection_id
        };
    }
    // Without a source name the server picks the default source.
    const collectionId = Object.keys(collectionIdToName).find(
        (id) => collectionIdToName[id] === origin.annotationSource
    );
    return { labelName: origin.labelName, collectionId: collectionId ?? null };
}
