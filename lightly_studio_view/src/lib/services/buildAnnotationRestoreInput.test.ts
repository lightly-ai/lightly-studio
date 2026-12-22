import { describe, expect, it } from 'vitest';
import type {
    AnnotationCollectionView,
    AnnotationView
} from '#lib/api/lightly_studio_local/index.ts';
import { buildAnnotationRestoreInput } from './buildAnnotationRestoreInput';

const annotation: AnnotationView = {
    sample_id: 'annotation-123',
    parent_sample_id: 'sample-456',
    annotation_collection_id: 'source-collection-abc',
    annotation_type: 'object_detection',
    annotation_label: { annotation_label_name: 'car' },
    object_detection_details: { x: 10, y: 20, width: 100, height: 50 },
    created_at: new Date()
};

const sources = [
    { collection_id: 'source-collection-abc', name: 'my-model-predictions' },
    { collection_id: 'source-collection-other', name: 'ground-truth' }
] as AnnotationCollectionView[];

describe('buildAnnotationRestoreInput', () => {
    it('restores a box in its source', () => {
        expect(buildAnnotationRestoreInput(annotation, 'label-id-car', sources)).toEqual({
            parent_sample_id: 'sample-456',
            annotation_type: 'object_detection',
            annotation_label_id: 'label-id-car',
            annotation_collection_name: 'my-model-predictions',
            x: 10,
            y: 20,
            width: 100,
            height: 50,
            segmentation_mask: undefined
        });
    });

    it('restores a polygon with its vertices', () => {
        const polygons: [number, number][][] = [
            [
                [0, 0],
                [10, 0],
                [10, 10]
            ]
        ];

        const input = buildAnnotationRestoreInput(
            {
                ...annotation,
                annotation_type: 'polygon',
                object_detection_details: undefined,
                polygon_details: { x: 0, y: 0, width: 10, height: 10, polygons }
            },
            'label-id-car',
            sources
        );

        expect(input).toEqual(expect.objectContaining({ annotation_type: 'polygon', polygons }));
    });

    it('restores a segmentation mask', () => {
        const input = buildAnnotationRestoreInput(
            {
                ...annotation,
                annotation_type: 'segmentation_mask',
                object_detection_details: undefined,
                segmentation_details: {
                    x: 15,
                    y: 25,
                    width: 200,
                    height: 150,
                    segmentation_mask: [1, 2, 3, 4, 5]
                }
            },
            'label-id-car',
            sources
        );

        expect(input).toEqual({
            parent_sample_id: 'sample-456',
            annotation_type: 'segmentation_mask',
            annotation_label_id: 'label-id-car',
            annotation_collection_name: 'my-model-predictions',
            x: 15,
            y: 25,
            width: 200,
            height: 150,
            segmentation_mask: [1, 2, 3, 4, 5]
        });
    });

    describe('cuboid', () => {
        const cuboidDetails = {
            frame_id: 'lidar-top',
            px: 1,
            py: 2,
            pz: 3,
            qx: 0,
            qy: 0,
            qz: 0.6,
            qw: 0.8,
            sx: 4,
            sy: 5,
            sz: 6,
            interpolated: true
        };
        const cuboid: AnnotationView = {
            ...annotation,
            annotation_type: 'cuboid_3d',
            object_detection_details: undefined,
            cuboid_3d_details: cuboidDetails,
            object_track_id: 'track-1'
        };

        it('restores a cuboid with its geometry, interpolation and track', () => {
            expect(buildAnnotationRestoreInput(cuboid, 'label-id-car', sources)).toEqual(
                expect.objectContaining({
                    annotation_type: 'cuboid_3d',
                    annotation_label_id: 'label-id-car',
                    annotation_collection_name: 'my-model-predictions',
                    cuboid_3d: cuboidDetails,
                    object_track_id: 'track-1'
                })
            );
        });

        it('restores an untracked cuboid without a track', () => {
            const input = buildAnnotationRestoreInput(
                { ...cuboid, object_track_id: null },
                'label-id-car',
                sources
            );

            expect(input).toEqual(
                expect.objectContaining({ cuboid_3d: cuboidDetails, object_track_id: null })
            );
        });
    });

    it('restores the set attribute values, but not the values from an earlier frame', () => {
        const input = buildAnnotationRestoreInput(
            {
                ...annotation,
                attribute_values: [
                    {
                        attribute: { attribute_id: 'visibility', name: 'visibility' },
                        option: { attribute_option_id: 'good', name: 'good' },
                        source: 'set'
                    },
                    {
                        attribute: { attribute_id: 'parked', name: 'parked' },
                        option: { attribute_option_id: 'yes', name: 'yes' },
                        source: 'inherited'
                    }
                ]
            },
            'label-id-car',
            sources
        );

        expect(input.attribute_values).toEqual([
            { attribute_id: 'visibility', attribute_option_id: 'good' }
        ]);
    });

    it('leaves the source unset for an unknown source', () => {
        const input = buildAnnotationRestoreInput(annotation, 'label-id-car', []);

        expect(input.annotation_collection_name).toBeUndefined();
    });
});
