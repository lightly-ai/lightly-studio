import { createMutation } from '@tanstack/svelte-query';
import { addSampleIdsToTagId, createTag } from '$lib/api/lightly_studio_local';
import { usePostHog, useTags } from '$lib/hooks';

const HTTP_CONFLICT = 409;

// One instance belongs to one completed preview, including its partially saved tag.
export function useSavePreviewTag(collectionId: string, ids: string[]) {
    const { loadTags } = useTags({ collection_id: collectionId, autoLoad: false });
    const { trackEvent } = usePostHog();
    const pending = new Map<string, string>();

    return createMutation(() => ({
        mutationFn: async (name: string) => {
            let tagId = pending.get(name);
            if (!tagId) {
                const { data, response } = await createTag({
                    path: { collection_id: collectionId },
                    body: { name }
                });
                if (!data) {
                    throw new Error(
                        response?.status === HTTP_CONFLICT
                            ? 'A tag with this name already exists. Choose another name.'
                            : 'Could not create the tag. Try again.'
                    );
                }
                tagId = data.tag_id;
                pending.set(name, tagId);
            }
            try {
                await addSampleIdsToTagId({
                    path: { collection_id: collectionId, tag_id: tagId },
                    body: { sample_ids: ids },
                    throwOnError: true
                });
            } catch {
                throw new Error(
                    'The tag was created. Click Save tag again to add the previewed images.'
                );
            }
            pending.delete(name);
            return name;
        },
        onSuccess: () => {
            void loadTags();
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
