import { createMutation } from '@tanstack/svelte-query';
import { addSampleIdsToTagId, createTag } from '$lib/api/lightly_studio_local';
import { useInvalidateAnnotationGridQueries, usePostHog, useTags } from '$lib/hooks';
import { useSaveCurrentView, type CurrentViewRequest } from './useSaveCurrentView';

interface SaveTagParams {
    name: string;
    direct?: CurrentViewRequest;
}

const HTTP_CONFLICT = 409;

export class TagAssignmentError extends Error {}

export function useSaveSamplingTag(
    collectionId: string,
    ids: string[],
    sampleType: 'image' | 'video'
) {
    const { loadTags } = useTags({ collection_id: collectionId, autoLoad: false });
    const invalidateGrids = useInvalidateAnnotationGridQueries();
    const { trackEvent } = usePostHog();
    const path = { collection_id: collectionId };
    const saveCurrentView = useSaveCurrentView(collectionId);
    let pendingTagId: string | undefined;

    async function getOrCreateTag(name: string) {
        if (pendingTagId) return pendingTagId;
        const { data, response } = await createTag({ path, body: { name } });
        if (data) {
            pendingTagId = data.tag_id;
            return pendingTagId;
        }
        if (response?.status === HTTP_CONFLICT) {
            throw new Error('A tag with this name already exists. Choose another name.');
        }
        throw new Error('Could not create the tag. Try again.');
    }

    return createMutation(() => ({
        mutationFn: async ({ name, direct }: SaveTagParams) => {
            if (direct) return saveCurrentView(name, direct);
            const tagId = await getOrCreateTag(name);
            try {
                await addSampleIdsToTagId({
                    path: { ...path, tag_id: tagId },
                    body: { sample_ids: ids },
                    throwOnError: true
                });
            } catch {
                throw new TagAssignmentError('The tag was created. Click Save tag to retry.');
            }
            pendingTagId = undefined;
            return { n_samples_selected: ids.length, n_samples_without_embedding: 0 };
        },
        onSuccess: (response, { direct }) => {
            if (!response.n_samples_selected) return;
            void loadTags();
            invalidateGrids(collectionId);
            if (direct) return;
            trackEvent('samples_tagged', {
                collection_id: collectionId,
                grid_type: sampleType + 's',
                sample_count: ids.length,
                is_new_tag: true,
                trigger: 'sampling_preview'
            });
        }
    }));
}
