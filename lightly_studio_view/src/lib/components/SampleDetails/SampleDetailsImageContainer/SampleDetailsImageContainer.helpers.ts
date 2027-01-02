import { isEqual } from 'lodash-es';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import type { AnnotationHighlight } from '#lib/components/SampleAnnotation/utils.ts';
import {
    getActiveTool,
    type BrushMode,
    type MaskShape,
    type SampleDetailsToolbarContext,
    type ToolbarStatus
} from '#lib/contexts/SampleDetailsToolbar.svelte.ts';
import { isPolygonAnnotation } from '#lib/services/types.ts';

/** The tools that show a crosshair at the pointer while editing. */
export const CROSSHAIR_TOOLS: ToolbarStatus[] = ['brush', 'bounding-box', 'polygon', 'slic'];

interface GetMaskLayerParams {
    toolbar: Pick<SampleDetailsToolbarContext, 'status' | 'panFrom' | 'polygon'>;
    isSegmentation: boolean;
    isEraser: boolean;
}

interface MaskLayer {
    mode: BrushMode;
    shape: MaskShape;
}

// The Polygon tool only adds to a mask.
const POLYGON_MASK_LAYER: MaskLayer = { mode: 'brush', shape: 'polygon' };

/** The mask layer to show, null for none. The Mask brush and the Polygon tool both edit masks. */
export const getMaskLayer = ({
    toolbar,
    isSegmentation,
    isEraser
}: GetMaskLayerParams): MaskLayer | null => {
    const shape = getMaskShape(toolbar);
    const isPanning = toolbar.status === 'drag';
    if (shape === 'polygon') {
        // A Space pan clears the annotation type, so a polygon keeps its layer, and its draft.
        return isPanning || isSegmentation ? POLYGON_MASK_LAYER : null;
    }
    if (shape !== 'freehand' || isPanning || !isSegmentation) return null;
    return { mode: isEraser ? 'eraser' : 'brush', shape };
};

const getMaskShape = (
    toolbar: Pick<SampleDetailsToolbarContext, 'status' | 'panFrom' | 'polygon'>
): MaskShape | null => {
    const activeTool = getActiveTool(toolbar);
    if (activeTool === 'brush') return 'freehand';
    if (activeTool === 'polygon' && toolbar.polygon.output === 'mask') return 'polygon';
    return null;
};

interface IsPanEnabledParams {
    status: ToolbarStatus;
    isDrawing?: boolean;
    isErasing?: boolean;
    // Set by an assisted labeling tool that uses drags on the image.
    blocksPan: boolean;
}

/**
 * The Drag tool and a Space pan always pan: no tool draws in the 'drag' status, but the Polygon
 * tool keeps its draft, and so `isDrawing`, during a Space pan.
 */
export const isPanEnabled = ({
    status,
    isDrawing,
    isErasing,
    blocksPan
}: IsPanEnabledParams): boolean => status === 'drag' || !(isDrawing || isErasing || blocksPan);

/**
 * Keeps the previous object for every annotation that did not change. TanStack cannot do
 * this here because `created_at` is a Date, so each refetch would redraw every annotation.
 */
export const reuseUnchangedAnnotations = (
    previous: AnnotationView[],
    next: AnnotationView[]
): AnnotationView[] => {
    const previousById = new Map(previous.map((annotation) => [annotation.sample_id, annotation]));
    return next.map((annotation) => {
        const old = previousById.get(annotation.sample_id);
        return old && isEqual(old, annotation) ? old : annotation;
    });
};

interface GetDrawerLabelParams {
    isAnnotationSelected: boolean;
    contextLabel: string | null | undefined;
    stickyClass: string | undefined;
}

/**
 * The class whose color the drawing tools use. A selected annotation keeps its class. Otherwise
 * the next annotation gets the sticky class, so the stroke shows that one.
 */
export const getDrawerLabel = ({
    isAnnotationSelected,
    contextLabel,
    stickyClass
}: GetDrawerLabelParams): string | null =>
    (isAnnotationSelected ? contextLabel : stickyClass) ?? null;

interface CanClearSelectionOnCanvasClickParams {
    isEditingMode: boolean;
    toolbarStatus: ToolbarStatus;
    isOnAnnotationDetailsView: boolean | undefined;
}

/**
 * A click on the canvas outside the annotations clears the selection. In Edit mode only the
 * Selection tool does this, because other tools use clicks to draw. The annotation details
 * page always selects its one annotation.
 */
export const canClearSelectionOnCanvasClick = ({
    isEditingMode,
    toolbarStatus,
    isOnAnnotationDetailsView
}: CanClearSelectionOnCanvasClickParams): boolean =>
    !isOnAnnotationDetailsView && (!isEditingMode || toolbarStatus === 'cursor');

interface GetEditablePolygonParams {
    annotations: AnnotationView[];
    selectedId: string | null | undefined;
    isEditingMode: boolean;
    activeTool: ToolbarStatus | undefined;
    isLocked: (annotationId: string) => boolean;
}

/**
 * The selected polygon, when the selection tool or the Polygon tool can edit it. Locked
 * annotations stay read-only.
 */
export const getEditablePolygon = ({
    annotations,
    selectedId,
    isEditingMode,
    activeTool,
    isLocked
}: GetEditablePolygonParams): AnnotationView | undefined => {
    const isEditTool = activeTool === 'cursor' || activeTool === 'polygon';
    const canEdit = isEditingMode && isEditTool;
    if (!canEdit || !selectedId || isLocked(selectedId)) return undefined;
    const selected = annotations.find((annotation) => annotation.sample_id === selectedId);
    return selected && isPolygonAnnotation(selected) ? selected : undefined;
};

interface GetAnnotationHighlightParams {
    annotationId: string;
    selectedId: string | null | undefined;
    isDrawing: boolean;
    addPartTargetId: string | null;
}

/**
 * The polygon that gets a new part stays highlighted. Drawing or adding a part fades the other
 * annotations. Otherwise a selection fades the other annotations.
 */
export const getAnnotationHighlight = ({
    annotationId,
    selectedId,
    isDrawing,
    addPartTargetId
}: GetAnnotationHighlightParams): AnnotationHighlight => {
    if (annotationId === addPartTargetId) return 'active';
    if (isDrawing || addPartTargetId) return 'disabled';
    if (!selectedId) return 'auto';
    return annotationId === selectedId ? 'active' : 'disabled';
};
