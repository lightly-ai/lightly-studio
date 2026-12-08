import type { TickDetailView } from '$lib/api/lightly_studio_local/types.gen';

/** The 3D segments of one line annotation, e.g. a skeleton, ready for rendering. */
export interface SceneLines {
    id: string;
    frameId: string;
    annotationClassId: string;
    /** The start and the end point of each segment, as x, y, z triples. */
    positions: Float32Array;
}

/** Maps the line annotations of a tick response to flat segment positions. */
export function tickAnnotationsToLines(
    annotations: Readonly<TickDetailView['annotations']>
): SceneLines[] {
    return annotations.flatMap((annotation) => {
        const details = annotation.lines_3d_details;
        if (!details) return [];
        return [
            {
                id: annotation.sample_id,
                frameId: details.frame_id,
                annotationClassId: annotation.annotation_label.annotation_label_name,
                positions: Float32Array.from(details.segments.flat(2))
            }
        ];
    });
}
