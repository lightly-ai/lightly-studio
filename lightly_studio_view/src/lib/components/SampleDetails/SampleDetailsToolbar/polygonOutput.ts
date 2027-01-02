import { AnnotationType } from '#lib/api/lightly_studio_local/index.ts';
import type { PolygonOutput } from '#lib/contexts/SampleDetailsToolbar.svelte.ts';

// A function, not a map: a module-level read of AnnotationType breaks the API mocks of tests
// that import the toolbar indirectly.
export const getPolygonAnnotationType = (output: PolygonOutput): AnnotationType =>
    output === 'mask' ? AnnotationType.SEGMENTATION_MASK : AnnotationType.POLYGON;

interface GetAllowedPolygonOutputsParams {
    isOnAnnotationDetailsView: boolean;
    canSegment: boolean;
}

/** The annotation details view shows the Polygon tool only for a mask, which it edits. */
export const getAllowedPolygonOutputs = ({
    isOnAnnotationDetailsView,
    canSegment
}: GetAllowedPolygonOutputsParams): PolygonOutput[] => {
    if (isOnAnnotationDetailsView) return canSegment ? ['mask'] : [];
    return canSegment ? ['polygon', 'mask'] : ['polygon'];
};

interface GetPolygonOutputOnActivateParams {
    /** The type of the selected annotation, undefined for no selection. */
    selectedType: string | undefined;
    /** The output that the Polygon tool used last. */
    lastOutput: PolygonOutput;
    /** The outputs that the view allows. Never empty. */
    allowedOutputs: PolygonOutput[];
}

/**
 * The output of the Polygon tool when the user opens it: the output of the selected annotation
 * type, else the last output, if the view allows it.
 */
export const getPolygonOutputOnActivate = ({
    selectedType,
    lastOutput,
    allowedOutputs
}: GetPolygonOutputOnActivateParams): PolygonOutput => {
    const selectedOutput = allowedOutputs.find(
        (output) => getPolygonAnnotationType(output) === selectedType
    );
    if (selectedOutput) return selectedOutput;
    return allowedOutputs.includes(lastOutput) ? lastOutput : allowedOutputs[0];
};
