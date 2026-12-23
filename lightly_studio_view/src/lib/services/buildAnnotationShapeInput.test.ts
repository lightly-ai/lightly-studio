import { describe, expect, it } from 'vitest';
import type {
    AnnotationView,
    Cuboid3dAnnotationView
} from '#lib/api/lightly_studio_local/index.ts';
import { buildAnnotationShapeInput } from './buildAnnotationShapeInput';

const baseAnnotation: AnnotationView = {
    sample_id: 'annotation-1',
    parent_sample_id: 'sample-1',
    annotation_collection_id: 'source-1',
    annotation_type: 'object_detection',
    annotation_label: { annotation_label_name: 'car' },
    created_at: new Date()
};

describe('buildAnnotationShapeInput', () => {
    it('builds the rectangle from object detection details', () => {
        const annotation: AnnotationView = {
            ...baseAnnotation,
            object_detection_details: { x: 1, y: 2, width: 3, height: 4 }
        };

        expect(buildAnnotationShapeInput(annotation)).toEqual({
            x: 1,
            y: 2,
            width: 3,
            height: 4
        });
    });

    it('builds the rectangle and mask from segmentation details', () => {
        const annotation: AnnotationView = {
            ...baseAnnotation,
            annotation_type: 'segmentation_mask',
            segmentation_details: { x: 1, y: 2, width: 3, height: 4, segmentation_mask: [0, 5] }
        };

        expect(buildAnnotationShapeInput(annotation)).toEqual({
            x: 1,
            y: 2,
            width: 3,
            height: 4,
            segmentation_mask: [0, 5]
        });
    });

    it('builds the polygons from polygon details', () => {
        const polygons: [number, number][][] = [
            [
                [0, 0],
                [10, 0],
                [10, 10]
            ]
        ];
        const annotation: AnnotationView = {
            ...baseAnnotation,
            annotation_type: 'polygon',
            polygon_details: { x: 0, y: 0, width: 10, height: 10, polygons }
        };

        expect(buildAnnotationShapeInput(annotation)).toEqual({ polygons });
    });

    it('builds the cuboid and leaves out the object track', () => {
        const cuboid: Cuboid3dAnnotationView = {
            frame_id: 'frame-1',
            px: 1,
            py: 2,
            pz: 3,
            qx: 0,
            qy: 0,
            qz: 0,
            qw: 1,
            sx: 4,
            sy: 5,
            sz: 6
        };
        const annotation: AnnotationView = {
            ...baseAnnotation,
            annotation_type: 'cuboid_3d',
            cuboid_3d_details: cuboid,
            object_track_id: 'track-1'
        };

        expect(buildAnnotationShapeInput(annotation)).toEqual({ cuboid_3d: cuboid });
    });

    it('builds the time span from temporal span details', () => {
        const annotation: AnnotationView = {
            ...baseAnnotation,
            annotation_type: 'classification',
            temporal_span_details: { start_time_s: 1.5, end_time_s: 3 }
        };

        expect(buildAnnotationShapeInput(annotation)).toEqual({
            start_time_s: 1.5,
            end_time_s: 3
        });
    });
});
