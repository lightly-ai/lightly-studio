import { describe, expect, it } from 'vitest';
import {
    canClearSelectionOnCanvasClick,
    getAnnotationHighlight,
    getDrawerLabel,
    getEditablePolygon,
    getMaskBrushLayer,
    isPanEnabled,
    reuseUnchangedAnnotations
} from './SampleDetailsImageContainer.helpers';
import type { AnnotationView } from '$lib/api/lightly_studio_local';
import type {
    SampleDetailsToolbarContext,
    ToolbarStatus
} from '$lib/contexts/SampleDetailsToolbar.svelte';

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

describe('getMaskBrushLayer', () => {
    const toolbar = (
        overrides: Partial<SampleDetailsToolbarContext>,
        brush: Partial<SampleDetailsToolbarContext['brush']> = {}
    ): SampleDetailsToolbarContext => ({
        status: 'brush',
        brush: { mode: 'brush', shape: 'freehand', size: 10, ...brush },
        slic: { level: 'medium', status: 'idle' },
        ...overrides
    });
    const layerParams = { isSegmentation: true, isEraser: false };

    it('picks the brush or eraser layer for the Mask brush on a segmentation mask', () => {
        expect(getMaskBrushLayer({ ...layerParams, toolbar: toolbar({}) })).toBe('brush');
        expect(getMaskBrushLayer({ ...layerParams, toolbar: toolbar({}), isEraser: true })).toBe(
            'eraser'
        );
    });

    it('shows no layer for another tool or annotation type', () => {
        expect(getMaskBrushLayer({ ...layerParams, toolbar: toolbar({ status: 'cursor' }) })).toBe(
            null
        );
        expect(
            getMaskBrushLayer({ ...layerParams, toolbar: toolbar({}), isSegmentation: false })
        ).toBe(null);
    });

    it('keeps the polygon layer during a Space pan from the Mask brush', () => {
        const panning = { status: 'drag' as const, panFrom: 'brush' as const };
        const params = { toolbar: toolbar(panning, { mode: 'eraser', shape: 'polygon' }) };

        expect(getMaskBrushLayer({ ...params, isSegmentation: false, isEraser: false })).toBe(
            'eraser'
        );
        expect(
            getMaskBrushLayer({ ...layerParams, toolbar: toolbar(panning, { shape: 'freehand' }) })
        ).toBe(null);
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
