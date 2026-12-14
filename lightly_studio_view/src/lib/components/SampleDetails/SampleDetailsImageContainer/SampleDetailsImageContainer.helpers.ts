import { isEqual } from 'lodash-es';
import type { AnnotationView } from '$lib/api/lightly_studio_local';
import type { AnnotationHighlight } from '$lib/components/SampleAnnotation/utils';
import type {
    BrushMode,
    SampleDetailsToolbarContext,
    ToolbarStatus
} from '$lib/contexts/SampleDetailsToolbar.svelte';
import { isPolygonAnnotation } from '$lib/services/types';

/** The tools that show a crosshair at the pointer while editing. */
export const CROSSHAIR_TOOLS: ToolbarStatus[] = ['brush', 'bounding-box', 'polygon', 'slic'];

interface GetMaskBrushLayerParams {
    toolbar: Pick<SampleDetailsToolbarContext, 'status' | 'panFrom' | 'brush'>;
    isSegmentation: boolean;
    isEraser: boolean;
}

/**
 * The Mask brush layer to show, null for none. A Space pan clears the annotation type, so the
 * polygon shape keeps its layer, and its draft, during the pan.
 */
export const getMaskBrushLayer = ({
    toolbar,
    isSegmentation,
    isEraser
}: GetMaskBrushLayerParams): BrushMode | null => {
    const isPanningPolygon =
        toolbar.status === 'drag' &&
        toolbar.panFrom === 'brush' &&
        toolbar.brush.shape === 'polygon';
    if (isPanningPolygon) return toolbar.brush.mode;
    if (toolbar.status !== 'brush' || !isSegmentation) return null;
    return isEraser ? 'eraser' : 'brush';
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
