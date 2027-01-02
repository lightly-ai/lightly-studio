import type { AnnotationCreateInput, AnnotationView } from '#lib/api/lightly_studio_local/index.ts';

type AnnotationShapeInput = Pick<
    AnnotationCreateInput,
    | 'x'
    | 'y'
    | 'width'
    | 'height'
    | 'segmentation_mask'
    | 'polygons'
    | 'cuboid_3d'
    | 'start_time_s'
    | 'end_time_s'
>;

type AnnotationShapeDetails = Pick<
    AnnotationView,
    | 'object_detection_details'
    | 'segmentation_details'
    | 'polygon_details'
    | 'cuboid_3d_details'
    | 'temporal_span_details'
>;

// TODO (Michal, 11/2026): Decide how a copy of a tracked annotation handles its object
// track. A copy now leaves the track out but keeps track data such as
// `cuboid_3d.interpolated`. Resolve this when copy and move support cuboids.
/**
 * Builds the shape fields of an AnnotationCreateInput from an existing annotation, so a new
 * annotation gets the same geometry. The result does not include the object track: a track has at
 * most one cuboid on each group, so a copy of a cuboid cannot be in the same track.
 */
export const buildAnnotationShapeInput = (
    annotation: AnnotationShapeDetails
): AnnotationShapeInput => {
    const rectangle = annotation.object_detection_details ?? annotation.segmentation_details;
    return {
        x: rectangle?.x,
        y: rectangle?.y,
        width: rectangle?.width,
        height: rectangle?.height,
        segmentation_mask: annotation.segmentation_details?.segmentation_mask,
        polygons: annotation.polygon_details?.polygons,
        cuboid_3d: annotation.cuboid_3d_details,
        start_time_s: annotation.temporal_span_details?.start_time_s,
        end_time_s: annotation.temporal_span_details?.end_time_s
    };
};
