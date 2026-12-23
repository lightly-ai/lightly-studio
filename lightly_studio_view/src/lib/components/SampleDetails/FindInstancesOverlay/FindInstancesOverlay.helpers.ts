import type { InstancesAnnotationRequest } from '#lib/api/lightly_studio_local/index.ts';
import type { boxFromPoints } from '#lib/components/SampleDetails/useDragBox/useDragBox.helpers.ts';

interface BuildInstancesRequestBodyParams {
    collectionId: string;
    sampleId: string;
    prompt: string;
    boxes: ReturnType<typeof boxFromPoints>[];
}

type CanGenerateInstancesParams = Pick<BuildInstancesRequestBodyParams, 'prompt'>;

// Boxes alone find only the boxed objects, so the endpoint needs a text prompt.
export const canGenerateInstances = ({ prompt }: CanGenerateInstancesParams): boolean =>
    prompt.trim().length > 0;

export const buildInstancesRequestBody = ({
    collectionId,
    sampleId,
    prompt,
    boxes
}: BuildInstancesRequestBodyParams): InstancesAnnotationRequest => ({
    collection_id: collectionId,
    sample_id: sampleId,
    text_prompt: prompt.trim(),
    boxes: boxes.length > 0 ? boxes : null
});
