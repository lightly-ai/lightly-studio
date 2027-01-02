import { getImagePreviewOrder } from '#lib/contexts/ImagePreviewOrder.ts';
import { createQuery, hashKey, queryOptions, type InfiniteData } from '@tanstack/svelte-query';
import { getSamplingViewCountKey } from '#lib/hooks/useInvalidateAnnotationGridQueries/index.ts';
import {
    getAllVideos,
    readImages,
    type SampleFilter
} from '#lib/api/lightly_studio_local/index.ts';
import {
    buildRequestBody,
    createImagesInfiniteOptions,
    type ImagesInfiniteParams
} from '#lib/hooks/useImagesInfinite/index.ts';
import { videoGridOptions, type VideoGridParams } from '#lib/hooks/useVideos/index.ts';
import type { SamplingView } from './samplingScope';

function gridKey(view: SamplingView, priorityIds?: string[]) {
    return view.mode === 'video'
        ? videoGridOptions(view).queryKey
        : createImagesInfiniteOptions({ ...view, priority_sample_ids: priorityIds }).queryKey;
}

export function observeSamplingGrid(getView: () => SamplingView) {
    const previewOrder = getImagePreviewOrder();
    // Observe the grid's existing pages without requesting another page.
    return createQuery<InfiniteData<{ total_count: number }>>(() => ({
        queryKey: gridKey(getView(), previewOrder?.idsFor(getView().collection_id)),
        enabled: false
    }));
}

function intersect(ids: string[], allowed?: string[] | null) {
    if (!allowed) return ids;
    const members = new Set(allowed);
    return ids.filter((id) => members.has(id));
}

type Constraint = { ids: string[] } | { missingField: string };

function constrain(sample: SampleFilter | null | undefined, constraint: Constraint): SampleFilter {
    if ('ids' in constraint) {
        return { ...sample, sample_ids: intersect(constraint.ids, sample?.sample_ids) };
    }
    return {
        ...sample,
        metadata_filters: [
            ...(sample?.metadata_filters ?? []),
            { key: constraint.missingField, op: 'in', value: [null] }
        ]
    };
}

export function countOptions(view: SamplingView, constraint: Constraint) {
    return view.mode === 'video'
        ? videoCountOptions(view, constraint)
        : imageCountOptions(view, constraint);
}

function videoCountOptions(view: VideoGridParams, constraint: Constraint) {
    const path = { collection_id: view.collection_id };
    const prefix = getSamplingViewCountKey(view.collection_id);
    const sample_filter = constrain(view.filter.sample_filter, constraint);
    const body = {
        filter: { ...view.filter, sample_filter },
        text_embedding: view.text_embedding
    };
    return queryOptions<number>({
        queryKey: [...prefix, body],
        queryFn: async ({ signal }) => {
            if (sample_filter.sample_ids?.length === 0) return 0;
            const { data } = await getAllVideos({
                path,
                body,
                query: { limit: 1 },
                signal,
                throwOnError: true
            });
            return data.total_count;
        }
    });
}

function imageCountOptions(view: ImagesInfiniteParams, constraint: Constraint) {
    const path = { collection_id: view.collection_id };
    const prefix = getSamplingViewCountKey(view.collection_id);
    const request = buildRequestBody(view, 0);
    const body = {
        ...request,
        pagination: { offset: 0, limit: 1 },
        ...('ids' in constraint
            ? { sample_ids: intersect(constraint.ids, request.sample_ids) }
            : {
                  filters: {
                      ...request.filters,
                      sample_filter: constrain(request.filters?.sample_filter, constraint)
                  }
              })
    };
    return queryOptions<number>({
        queryKey: [...prefix, body],
        queryFn: async ({ signal }) => {
            if (body.sample_ids?.length === 0) return 0;
            const { data } = await readImages({ path, body, signal, throwOnError: true });
            return data.total_count;
        }
    });
}

export interface SamplingResult {
    ids: string[];
    view: SamplingView;
}

export function usePreviewMatchCount(
    result: SamplingResult | undefined,
    getView: () => SamplingView
) {
    const originalKey = result && hashKey(gridKey(result.view));
    const ids = result?.ids ?? [];
    return createQuery(() => {
        const view = getView();
        return {
            ...countOptions(view, { ids }),
            enabled:
                result?.view.collection_id === view.collection_id &&
                originalKey !== hashKey(gridKey(view)) &&
                (view.mode !== 'classifier' || Boolean(view.classifierSamples))
        };
    });
}
