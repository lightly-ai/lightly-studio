import { DEFAULT_BRUSH_SIZE } from './brushSize';
import { getContext, setContext } from 'svelte';

export type BrushMode = 'brush' | 'eraser';
/** How a mask layer takes input: brush strokes, or the polygons of the Polygon tool. */
export type MaskShape = 'freehand' | 'polygon';
/** The annotation type that the Polygon tool saves. */
export type PolygonOutput = 'polygon' | 'mask';
export type SlicLevel = 'coarse' | 'medium' | 'fine';
export type SlicStatus = 'idle' | 'computing' | 'ready' | 'error';
export type AssistedLabelingStatus = 'smart-select' | 'find-instances' | 'label-with-model';
export type ToolbarStatus =
    | 'bounding-box'
    | 'polygon'
    | 'brush'
    | 'eraser'
    | 'drag'
    | 'cursor'
    | 'slic'
    | AssistedLabelingStatus;

export type SampleDetailsToolbarContext = {
    status: ToolbarStatus;
    // The status a Space pan interrupted, restored when the pan ends.
    panFrom?: ToolbarStatus;
    brush: {
        mode: BrushMode;
        // Diameter in image pixels.
        size: number;
    };
    polygon: {
        output: PolygonOutput;
    };
    slic: {
        level: SlicLevel;
        status: SlicStatus;
    };
};

const CONTEXT_KEY = 'sample-details-toolbar-type';

export function createSampleDetailsToolbarContext(
    initiaValue: SampleDetailsToolbarContext = {
        status: 'cursor',
        brush: { mode: 'brush', size: DEFAULT_BRUSH_SIZE },
        polygon: { output: 'polygon' },
        slic: { level: 'medium', status: 'idle' }
    }
): SampleDetailsToolbarContext {
    const existingContext = getContext<SampleDetailsToolbarContext | undefined>(CONTEXT_KEY);
    if (existingContext) {
        return existingContext;
    }

    const context: SampleDetailsToolbarContext = $state(initiaValue);
    setContext(CONTEXT_KEY, context);
    return context;
}

export function useSampleDetailsToolbarContext(): {
    context: SampleDetailsToolbarContext;
    setBrushMode: (mode: BrushMode) => void;
    setBrushSize: (size: number) => void;
    setPolygonOutput: (output: PolygonOutput) => void;
    setSlicLevel: (level: SlicLevel) => void;
    setSlicStatus: (status: SlicStatus) => void;
    setStatus: (status: ToolbarStatus) => void;
} {
    const context = getContext<SampleDetailsToolbarContext>(CONTEXT_KEY);

    if (!context) {
        throw new Error('SampleDetailsToolbarContext not found');
    }

    function setBrushMode(mode: BrushMode) {
        context.brush.mode = mode;
    }

    function setBrushSize(size: number) {
        context.brush.size = size;
    }

    function setPolygonOutput(output: PolygonOutput) {
        context.polygon.output = output;
    }

    function setSlicLevel(level: SlicLevel) {
        context.slic.level = level;
    }

    function setSlicStatus(status: SlicStatus) {
        context.slic.status = status;
    }

    function setStatus(status: ToolbarStatus) {
        context.status = status;
    }

    return {
        context,
        setBrushMode,
        setBrushSize,
        setPolygonOutput,
        setSlicLevel,
        setSlicStatus,
        setStatus
    };
}

export const isAssistedLabelingStatus = (status: ToolbarStatus): status is AssistedLabelingStatus =>
    status === 'smart-select' || status === 'find-instances' || status === 'label-with-model';

/** The tool in use: a Space pan keeps the tool it interrupts. */
export const getActiveTool = (
    context: Pick<SampleDetailsToolbarContext, 'status' | 'panFrom'>
): ToolbarStatus | undefined => (context.status === 'drag' ? context.panFrom : context.status);
