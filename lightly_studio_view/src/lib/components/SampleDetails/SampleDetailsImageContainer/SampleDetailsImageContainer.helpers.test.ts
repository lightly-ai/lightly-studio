import { describe, expect, it } from 'vitest';
import {
    canClearSelectionOnCanvasClick,
    getAnnotationHighlight,
    getDrawerLabel,
    getEditablePolygon,
    getMaskLayer,
    isPanEnabled,
    reuseUnchangedAnnotations
} from './SampleDetailsImageContainer.helpers';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import type { MaskEdits } from '#lib/services/maskEditStore/index.ts';
import { applyMaskEdits } from '../applyMaskEdits';
import type {
    BrushMode,
    SampleDetailsToolbarContext,
    ToolbarStatus
} from '#lib/contexts/SampleDetailsToolbar.svelte.ts';

const params = {
    status: 'cursor' as ToolbarStatus,
    isDrawing: false,
    isErasing: false,
    blocksPan: false
};

describe('isPanEnabled', () => {
    it('enables panning without an active drawing tool', () => {
        expect(isPanEnabled(params)).toBe(true);
    });

    it('disables panning while drawing or erasing', () => {
        expect(isPanEnabled({ ...params, isDrawing: true })).toBe(false);
        expect(isPanEnabled({ ...params, isErasing: true })).toBe(false);
    });

    it('disables panning for an assisted labeling tool that blocks it', () => {
        expect(isPanEnabled({ ...params, blocksPan: true })).toBe(false);
    });

    it('enables panning in the drag status while drawing, but not for the Polygon tool', () => {
        expect(isPanEnabled({ ...params, status: 'drag', isDrawing: true })).toBe(true);
        expect(isPanEnabled({ ...params, status: 'polygon', isDrawing: true })).toBe(false);
    });
});

describe('getMaskLayer', () => {
    const toolbar = (
        overrides: Partial<SampleDetailsToolbarContext>,
        brushMode: BrushMode = 'brush'
    ): SampleDetailsToolbarContext => ({
        status: 'brush',
        brush: { mode: brushMode, size: 10 },
        polygon: { output: 'mask' },
        slic: { level: 'medium', status: 'idle' },
        ...overrides
    });
    const layerParams = { isSegmentation: true, isEraser: false };

    it('draws freehand with the Mask brush, in the brush or eraser mode', () => {
        expect(getMaskLayer({ ...layerParams, toolbar: toolbar({}) })).toEqual({
            mode: 'brush',
            shape: 'freehand'
        });
        expect(getMaskLayer({ ...layerParams, toolbar: toolbar({}), isEraser: true })).toEqual({
            mode: 'eraser',
            shape: 'freehand'
        });
    });

    it('draws polygons with the Polygon tool only when it saves masks', () => {
        expect(getMaskLayer({ ...layerParams, toolbar: toolbar({ status: 'polygon' }) })).toEqual({
            mode: 'brush',
            shape: 'polygon'
        });
        const polygonOutput = toolbar({ status: 'polygon', polygon: { output: 'polygon' } });
        expect(getMaskLayer({ ...layerParams, toolbar: polygonOutput })).toBe(null);
    });

    it('shows no layer for another tool or annotation type', () => {
        expect(getMaskLayer({ ...layerParams, toolbar: toolbar({ status: 'cursor' }) })).toBe(null);
        expect(getMaskLayer({ ...layerParams, toolbar: toolbar({}), isSegmentation: false })).toBe(
            null
        );
    });

    it('adds with the Polygon tool, also when the Mask brush is in eraser mode', () => {
        const polygonTool = toolbar({ status: 'polygon' }, 'eraser');
        expect(getMaskLayer({ ...layerParams, toolbar: polygonTool, isEraser: true })).toEqual({
            mode: 'brush',
            shape: 'polygon'
        });
    });

    it('keeps the polygon layer during a Space pan, but not the freehand layer', () => {
        const panningPolygon = toolbar({ status: 'drag', panFrom: 'polygon' });
        expect(
            getMaskLayer({ toolbar: panningPolygon, isSegmentation: false, isEraser: false })
        ).toEqual({ mode: 'brush', shape: 'polygon' });

        const panningBrush = toolbar({ status: 'drag', panFrom: 'brush' });
        expect(getMaskLayer({ ...layerParams, toolbar: panningBrush })).toBe(null);
    });
});

describe('reuseUnchangedAnnotations', () => {
    const box = (sample_id: string, x: number) =>
        ({ sample_id, created_at: new Date(0), object_detection_details: { x } }) as AnnotationView;

    it('keeps unchanged annotations and takes changed or new ones', () => {
        const previous = [box('a', 1), box('b', 1)];
        const next = reuseUnchangedAnnotations(previous, [box('a', 1), box('b', 2), box('c', 1)]);

        expect(next[0]).toBe(previous[0]);
        expect(next[1]).not.toBe(previous[1]);
        expect(next.map((annotation) => annotation.sample_id)).toEqual(['a', 'b', 'c']);
    });

    it('reuses an edited annotation when the reload returns the same mask', () => {
        const savedMask = { x: 1, y: 0, width: 2, height: 1, segmentation_mask: [1, 2, 1] };
        const cached = {
            sample_id: 'mask-1',
            created_at: new Date(0),
            segmentation_details: { x: 0, y: 0, width: 1, height: 1, segmentation_mask: [0, 1, 3] }
        } as AnnotationView;
        const edits: MaskEdits = new Map([
            [
                'mask-1',
                {
                    kind: 'mask',
                    pixels: new Uint8Array([0, 1, 1, 0]),
                    encoded: { rle: [1, 2, 1], boundingBox: { x: 1, y: 0, width: 2, height: 1 } },
                    origin: { kind: 'existing', annotation: cached }
                }
            ]
        ]);
        const shown = reuseUnchangedAnnotations([], applyMaskEdits([cached], edits));
        const reloaded = { ...cached, created_at: new Date(0), segmentation_details: savedMask };

        expect(reuseUnchangedAnnotations(shown, [reloaded])[0]).toBe(shown[0]);
    });
});

describe('getDrawerLabel', () => {
    it('uses the sticky class when nothing is selected', () => {
        expect(
            getDrawerLabel({ isAnnotationSelected: false, contextLabel: 'cat', stickyClass: 'dog' })
        ).toBe('dog');
    });

    it('has no class when nothing is selected and no class is sticky', () => {
        expect(
            getDrawerLabel({
                isAnnotationSelected: false,
                contextLabel: 'cat',
                stickyClass: undefined
            })
        ).toBeNull();
    });

    it('uses the class of the selected annotation', () => {
        expect(
            getDrawerLabel({ isAnnotationSelected: true, contextLabel: 'cat', stickyClass: 'dog' })
        ).toBe('cat');
    });
});

describe('canClearSelectionOnCanvasClick', () => {
    const clearParams = {
        isEditingMode: true,
        toolbarStatus: 'cursor' as const,
        isOnAnnotationDetailsView: false
    };

    it('clears with the Selection tool in Edit mode, and with any tool outside Edit mode', () => {
        expect(canClearSelectionOnCanvasClick(clearParams)).toBe(true);
        expect(
            canClearSelectionOnCanvasClick({
                ...clearParams,
                isEditingMode: false,
                toolbarStatus: 'brush'
            })
        ).toBe(true);
    });

    it('keeps the selection with a drawing tool in Edit mode', () => {
        expect(canClearSelectionOnCanvasClick({ ...clearParams, toolbarStatus: 'brush' })).toBe(
            false
        );
    });

    it('keeps the selection on the annotation details page', () => {
        expect(
            canClearSelectionOnCanvasClick({ ...clearParams, isOnAnnotationDetailsView: true })
        ).toBe(false);
    });
});

describe('getEditablePolygon', () => {
    const polygon = {
        sample_id: 'polygon',
        annotation_type: 'polygon',
        polygon_details: { x: 0, y: 0, width: 1, height: 1, polygons: [] }
    } as unknown as AnnotationView;
    const box = { sample_id: 'box', annotation_type: 'object_detection' } as AnnotationView;
    const editParams = {
        annotations: [polygon, box],
        selectedId: 'polygon',
        isEditingMode: true,
        activeTool: 'cursor' as ToolbarStatus | undefined,
        isLocked: () => false
    };

    it('returns the selected polygon with the selection tool in Edit mode', () => {
        expect(getEditablePolygon(editParams)).toBe(polygon);
    });

    it('returns the selected polygon with the Polygon tool', () => {
        expect(getEditablePolygon({ ...editParams, activeTool: 'polygon' })).toBe(polygon);
    });

    it('returns nothing for a box, a locked polygon and the Drag tool', () => {
        expect(getEditablePolygon({ ...editParams, selectedId: 'box' })).toBeUndefined();
        expect(getEditablePolygon({ ...editParams, isLocked: () => true })).toBeUndefined();
        // The Drag tool, unlike a Space pan, interrupts no tool.
        expect(getEditablePolygon({ ...editParams, activeTool: undefined })).toBeUndefined();
    });

    it('returns nothing outside Edit mode or for a selected ID that is not shown', () => {
        expect(getEditablePolygon({ ...editParams, isEditingMode: false })).toBeUndefined();
        expect(getEditablePolygon({ ...editParams, selectedId: 'hidden' })).toBeUndefined();
    });
});

describe('getAnnotationHighlight', () => {
    const highlightParams = {
        annotationId: 'a',
        selectedId: null,
        isDrawing: false,
        addPartTargetId: null
    };

    it('highlights the add-part target and disables the others', () => {
        const withTarget = { ...highlightParams, selectedId: 'b', addPartTargetId: 'b' };

        expect(getAnnotationHighlight({ ...withTarget, annotationId: 'b' })).toBe('active');
        expect(getAnnotationHighlight(withTarget)).toBe('disabled');
    });

    it('disables every annotation while drawing without an add-part target', () => {
        expect(getAnnotationHighlight({ ...highlightParams, isDrawing: true })).toBe('disabled');
    });

    it('keeps the add-part target active and disables the others while drawing', () => {
        const withTarget = {
            ...highlightParams,
            selectedId: 'b',
            addPartTargetId: 'b',
            isDrawing: true
        };

        expect(getAnnotationHighlight({ ...withTarget, annotationId: 'b' })).toBe('active');
        expect(getAnnotationHighlight(withTarget)).toBe('disabled');
    });

    it('highlights the selected annotation without a target and without a draft', () => {
        expect(getAnnotationHighlight(highlightParams)).toBe('auto');
        expect(getAnnotationHighlight({ ...highlightParams, selectedId: 'a' })).toBe('active');
        expect(getAnnotationHighlight({ ...highlightParams, selectedId: 'b' })).toBe('disabled');
    });
});
