import type { InstancesAnnotationRequest } from '$lib/api/lightly_studio_local';
import { InstancesAnnotationRequestSchema } from '$lib/api/lightly_studio_local/schemas.gen';
import type { boxFromPoints } from '$lib/components/SampleDetails/useDragBox/useDragBox.helpers';

export const DEFAULT_MAX_INSTANCES: number =
    InstancesAnnotationRequestSchema.properties.max_instances.default;

interface BuildInstancesRequestBodyParams {
    collectionId: string;
    sampleId: string;
    prompt: string;
    searchArea: ReturnType<typeof boxFromPoints> | null;
    maxInstances: number;
}

type CanGenerateInstancesParams = Pick<BuildInstancesRequestBodyParams, 'prompt'>;

// A search area limits where to look. The prompt specifies what to find.
export const canGenerateInstances = ({ prompt }: CanGenerateInstancesParams): boolean =>
    prompt.trim().length > 0;

export const buildInstancesRequestBody = ({
    collectionId,
    sampleId,
    prompt,
    searchArea,
    maxInstances
}: BuildInstancesRequestBodyParams): InstancesAnnotationRequest => ({
    collection_id: collectionId,
    sample_id: sampleId,
    text_prompt: prompt.trim(),
    search_area: searchArea,
    max_instances: maxInstances
});
