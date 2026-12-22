import { describe, expect, it, vi } from 'vitest';
import type {
    AnnotationView,
    CameraProjectionView,
    Cuboid3dAnnotationView
} from '#lib/api/lightly_studio_local/types.gen.ts';
import type { PointBatch } from '#lib/components/PointCloudViewer/index.ts';
import { createSegmentedPointBatch } from '#lib/hooks/useCloudPointFrame/createSegmentedPointBatch.ts';
import { mergePointBatches } from '#lib/hooks/useCloudPointFrame/mergePointBatches.ts';
import { DEFAULT_PROJECTION_SETTINGS } from './projectionSettings';
import {
    DASH_PATTERN_PX,
    drawProjectionOverlay,
    projectCuboid,
    projectCuboidFaces,
    projectCuboidWireframe,
    projectPoint,
    projectPointCloud,
    projectPointCloudData
} from './projectionOverlay';

const projection: CameraProjectionView = {
    width: 100,
    height: 80,
    camera_matrix: [10, 0, 50, 0, 10, 40, 0, 0, 1],
    scene_to_camera: [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
};

describe('projectionOverlay', () => {
    it('keeps camera projections identical when the scene retains separate sensor batches', () => {
        const segments = [
            {
                positions: new Float32Array([0, 0, 2]),
                intensities: new Float32Array([10]),
                count: 1
            },
            {
                positions: new Float32Array([1, 0, 2]),
                intensities: new Float32Array([20]),
                count: 1
            }
        ];
        const packed = mergePointBatches(segments);
        const retained = createSegmentedPointBatch(segments);
        expect(projectPointCloudData(retained, projection, 5000, true)).toEqual(
            projectPointCloudData(packed, projection, 5000, true)
        );
        expect(projectPointCloud(retained, projection)).toEqual(
            projectPointCloud(packed, projection)
        );
    });
    it('projects a point with the camera matrix', () => {
        expect(projectPoint([1, 2, 2], projection)).toEqual({ x: 55, y: 50 });
    });

    it('drops points behind the camera and outside the image', () => {
        expect(projectPoint([0, 0, -1], projection)).toBeNull();
        const batch: PointBatch = {
            positions: new Float32Array([0, 0, 2, 20, 0, 2]),
            intensities: new Float32Array(2),
            count: 2
        };
        expect(projectPointCloud(batch, projection)).toEqual([{ x: 50, y: 40 }]);
    });

    it('filters visible points before limiting the projected point count', () => {
        const batch: PointBatch = {
            positions: new Float32Array([20, 0, 2, 0, 0, 2, 21, 0, 2, 1, 0, 2]),
            intensities: new Float32Array(4),
            count: 4
        };

        expect(projectPointCloudData(batch, projection, 2)).toHaveLength(2);
    });

    it('clips a cuboid edge when the cuboid intersects the image boundary', () => {
        const segments = projectCuboid(
            {
                frame_id: 'scene',
                px: 60,
                py: 0,
                pz: 10,
                qx: 0,
                qy: 0,
                qz: 0,
                qw: 1,
                sx: 30,
                sy: 2,
                sz: 2,
                interpolated: false
            },
            projection
        );

        expect(segments.length).toBeGreaterThan(0);
        expect(segments.some(({ start, end }) => start.x === 100 || end.x === 100)).toBe(true);
    });

    it('does not return segments for a cuboid outside the image', () => {
        const segments = projectCuboid(
            {
                frame_id: 'scene',
                px: 100,
                py: 0,
                pz: 10,
                qx: 0,
                qy: 0,
                qz: 0,
                qw: 1,
                sx: 1,
                sy: 1,
                sz: 1,
                interpolated: false
            },
            projection
        );

        expect(segments).toEqual([]);
    });

    it('keeps a cuboid face when only part of it is in front of the camera', () => {
        const faces = projectCuboidFaces(
            {
                frame_id: 'scene',
                px: 0,
                py: 0,
                pz: 0.5,
                qx: 0,
                qy: 0,
                qz: 0,
                qw: 1,
                sx: 2,
                sy: 2,
                sz: 2,
                interpolated: false
            },
            projection
        );

        expect(faces).toHaveLength(5);
        expect(faces.every((face) => face.length === 4)).toBe(true);
        expect(faces.flat().every(({ x, y }) => Number.isFinite(x) && Number.isFinite(y))).toBe(
            true
        );
    });

    it('keeps the cuboid wireframe when some corners are behind the camera', () => {
        const segments = projectCuboidWireframe(
            {
                frame_id: 'scene',
                px: 0,
                py: 0,
                pz: 0.5,
                qx: 0,
                qy: 0,
                qz: 0,
                qw: 1,
                sx: 2,
                sy: 2,
                sz: 2,
                interpolated: false
            },
            projection
        );

        expect(segments).toHaveLength(8);
        const clippedEdges = segments.filter(({ start, end }) =>
            [start, end].some(({ x, y }) => x === 0 || x === 100 || y === 0 || y === 80)
        );
        expect(clippedEdges).toHaveLength(4);
    });
});

describe('drawProjectionOverlay', () => {
    const cuboid: Cuboid3dAnnotationView = {
        frame_id: 'scene',
        px: 0,
        py: 0,
        pz: 10,
        qx: 0,
        qy: 0,
        qz: 0,
        qw: 1,
        sx: 2,
        sy: 2,
        sz: 2,
        interpolated: false
    };
    const annotationSettings = { ...DEFAULT_PROJECTION_SETTINGS, showPoints: false };

    it('draws a cuboid in the color of its annotation class', () => {
        const canvas = createRecordingContext();

        drawProjectionOverlay(
            canvas.context,
            projection,
            undefined,
            [createAnnotation('car', cuboid)],
            annotationSettings,
            [{ id: 'car', color: 'blue' }]
        );

        expect(canvas.fillColors).toHaveLength(6);
        expect(new Set(canvas.fillColors)).toEqual(new Set(['blue']));
        expect(canvas.strokeColors).toEqual(['blue']);
    });

    it('draws a cuboid without an annotation class color in the default color', () => {
        const canvas = createRecordingContext();

        drawProjectionOverlay(
            canvas.context,
            projection,
            undefined,
            [createAnnotation('car', cuboid)],
            annotationSettings
        );

        expect(canvas.strokeColors).toEqual(['#ff5c5c']);
    });

    it('skips annotations without a cuboid', () => {
        const canvas = createRecordingContext();

        drawProjectionOverlay(
            canvas.context,
            projection,
            undefined,
            [createAnnotation('car', null)],
            annotationSettings
        );

        expect(canvas.fillColors).toEqual([]);
        expect(canvas.strokeColors).toEqual([]);
    });

    it('colors points with their RGB values in RGB mode', () => {
        const canvas = createRecordingContext();
        const batch: PointBatch = {
            positions: new Float32Array([0, 0, 2]),
            intensities: new Float32Array(1),
            colors: new Float32Array([1, 0, 0.5]),
            count: 1
        };

        drawProjectionOverlay(canvas.context, projection, batch, [], {
            ...DEFAULT_PROJECTION_SETTINGS,
            colorMode: 'rgb',
            showAnnotations: false
        });

        expect(canvas.fillColors).toEqual(['rgba(0, 0, 0, 0.8)', 'rgb(255,0,128)']);
    });

    it('colors points without RGB values gray in RGB mode', () => {
        const canvas = createRecordingContext();
        const batch: PointBatch = {
            positions: new Float32Array([0, 0, 2]),
            intensities: new Float32Array(1),
            count: 1
        };

        drawProjectionOverlay(canvas.context, projection, batch, [], {
            ...DEFAULT_PROJECTION_SETTINGS,
            colorMode: 'rgb',
            showAnnotations: false
        });

        expect(canvas.fillColors).toEqual(['rgba(0, 0, 0, 0.8)', 'rgb(128,128,128)']);
    });

    it('draws each cuboid with the line style and opacity of its source', () => {
        const canvas = createRecordingContext();

        drawProjectionOverlay(
            canvas.context,
            projection,
            undefined,
            [createAnnotation('car', cuboid, 'pred'), createAnnotation('car', cuboid, 'gt')],
            annotationSettings,
            [],
            { pred: { lineStyle: 'dashed', opacity: 0.5 } }
        );

        expect(canvas.strokeAlphas).toEqual([0.5, 1]);
        expect(new Set(canvas.fillAlphas.slice(0, 6))).toEqual(new Set([0.1]));
        expect(new Set(canvas.fillAlphas.slice(6))).toEqual(new Set([0.2]));
        expect(canvas.lineDashes).toEqual([DASH_PATTERN_PX, []]);
    });
});

function createAnnotation(
    annotationLabelName: string,
    cuboid: Cuboid3dAnnotationView | null,
    annotationSourceId = 'source'
): AnnotationView {
    return {
        annotation_collection_id: annotationSourceId,
        annotation_label: { annotation_label_name: annotationLabelName },
        cuboid_3d_details: cuboid
    } as unknown as AnnotationView;
}

/** Records the color and opacity of each fill and stroke, and the line dashes, on a fake canvas context. */
function createRecordingContext() {
    const fillColors: string[] = [];
    const strokeColors: string[] = [];
    const fillAlphas: number[] = [];
    const strokeAlphas: number[] = [];
    const lineDashes: number[][] = [];
    const context = {
        fillStyle: '',
        strokeStyle: '',
        globalAlpha: 1,
        lineWidth: 1,
        clearRect: vi.fn(),
        beginPath: vi.fn(),
        moveTo: vi.fn(),
        lineTo: vi.fn(),
        closePath: vi.fn(),
        fillRect: () => fillColors.push(context.fillStyle),
        fill: () => {
            fillColors.push(context.fillStyle);
            fillAlphas.push(context.globalAlpha);
        },
        stroke: () => {
            strokeColors.push(context.strokeStyle);
            strokeAlphas.push(context.globalAlpha);
        },
        setLineDash: (pattern: number[]) => lineDashes.push(pattern)
    };
    return {
        context: context as unknown as CanvasRenderingContext2D,
        fillColors,
        strokeColors,
        fillAlphas,
        strokeAlphas,
        lineDashes
    };
}
