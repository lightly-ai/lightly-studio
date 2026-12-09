import { createMutation } from '@tanstack/svelte-query';
import { addSampleIdsToTagId, createTag } from '$lib/api/lightly_studio_local';
import { useInvalidateAnnotationGridQueries, usePostHog, useTags } from '$lib/hooks';

const HTTP_CONFLICT = 409;

export class TagAssignmentError extends Error {}

export function useSavePreviewTag(collectionId: string, ids: string[]) {
    const { loadTags } = useTags({ collection_id: collectionId, autoLoad: false });
    const invalidateGrids = useInvalidateAnnotationGridQueries();
    const { trackEvent } = usePostHog();
    const path = { collection_id: collectionId };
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
        mutationFn: async (name: string) => {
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
            return name;
        },
        onSuccess: () => {
            void loadTags();
            invalidateGrids(collectionId);
            trackEvent('samples_tagged', {
                collection_id: collectionId,
                grid_type: 'images',
                sample_count: ids.length,
                is_new_tag: true,
                trigger: 'sampling_preview'
            });
        }
    }));
}
