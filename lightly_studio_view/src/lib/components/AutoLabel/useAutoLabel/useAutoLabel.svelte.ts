import { createMutation, createQuery, keepPreviousData } from '@tanstack/svelte-query';
import { get } from 'svelte/store';
import { getErrorMessage } from '$lib/api/ApiError';
import { estimateAutoLabel, type AutoLabelRequest } from '$lib/api/lightly_studio_local';
import { startAutoLabelMutation } from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
import {
    useAnnotationLabels,
    useAssistedLabelingStatus,
    useFramesFilter,
    useImageFilters,
    useLabelingModels
} from '$lib/hooks';
import { buildLabeler, type AutoLabelFormValues } from '../autoLabelForm';
import { useAutoLabelJob } from '../useAutoLabelJob';

export type AutoLabelSampleType = 'image' | 'video_frame';

interface UseAutoLabelParams {
    collectionId: string;
    sampleType: AutoLabelSampleType;
    values: AutoLabelFormValues;
    onStarted: () => void;
}

export function useAutoLabel(getParams: () => UseAutoLabelParams) {
    const { collectionId, sampleType } = getParams();
    // Captured once per opening, so later filter changes cannot change the labeled samples
    const contextFilter = captureContextFilter(sampleType);
    const labelingModels = useLabelingModels(() => ({ collectionId, enabled: true }));
    const assistedLabelingStatus = useAssistedLabelingStatus();
    const annotationLabels = useAnnotationLabels(() => ({ collectionId }));
    const { setActiveJob } = useAutoLabelJob();
    const startMutation = createMutation(() => startAutoLabelMutation());

    const request = $derived(buildRequest(collectionId, contextFilter, getParams().values));
    const estimateQuery = createQuery(() => ({
        queryKey: ['autoLabelEstimate', request],
        queryFn: async ({ signal }) => {
            const { data } = await estimateAutoLabel({
                body: request!,
                signal,
                throwOnError: true
            });
            return data;
        },
        enabled: request !== null,
        placeholderData: keepPreviousData
    }));
    const classNames = $derived(
        (annotationLabels.data ?? []).map((label) => label.annotation_label_name)
    );
    let error = $state<string | undefined>();

    async function start() {
        if (request === null || startMutation.isPending) return;
        error = undefined;
        try {
            const { job_id } = await startMutation.mutateAsync({ body: request });
            setActiveJob({
                jobId: job_id,
                collectionId,
                annotationSource: request.annotation_source
            });
            getParams().onStarted();
        } catch (startError) {
            error = getErrorMessage(startError, 'Unable to start auto-labeling.');
        }
    }

    return {
        get models() {
            return labelingModels.models;
        },
        get sam3DisabledReason() {
            return assistedLabelingStatus.disabledReason;
        },
        get existingClassNames() {
            return classNames;
        },
        get estimate() {
            return estimateQuery.data;
        },
        get canStart() {
            return request !== null && (estimateQuery.data?.samples_to_label ?? 0) > 0;
        },
        get pending() {
            return startMutation.isPending;
        },
        get error() {
            return error;
        },
        start
    };
}

function captureContextFilter(sampleType: AutoLabelSampleType): AutoLabelRequest['context_filter'] {
    if (sampleType === 'image') {
        return structuredClone({
            ...get(useImageFilters().imageFilter),
            filter_type: 'image' as const
        });
    }
    return structuredClone({
        ...get(useFramesFilter().frameFilter),
        filter_type: 'video_frame' as const
    });
}

function buildRequest(
    collectionId: string,
    contextFilter: AutoLabelRequest['context_filter'],
    values: AutoLabelFormValues
): AutoLabelRequest | null {
    const labeler = buildLabeler(values);
    const annotationSource = values.annotationSource.trim();
    if (labeler === null || annotationSource.length === 0) return null;
    return {
        collection_id: collectionId,
        context_filter: contextFilter,
        annotation_source: annotationSource,
        labeler,
        relabel: values.relabel
    };
}
