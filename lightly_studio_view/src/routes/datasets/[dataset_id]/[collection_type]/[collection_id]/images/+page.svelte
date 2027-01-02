<script lang="ts">
    import { Images } from '#lib/components/index.js';
    import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.js';
    import { useTags } from '#lib/hooks/useTags/useTags.ts';
    import { page } from '$app/state';

    const { data } = $props();

    const sampleSize = $derived(data.sampleSize);
    const textEmbedding = $derived(data.globalStorage.textEmbedding);

    const collection_id = $derived(page.params.collection_id!);

    const { lastGridType } = useGlobalStorage();

    // The grid loads the tags.
    const { clearTagsSelected } = useTags({ collection_id: () => collection_id, autoLoad: false });

    $effect(() => {
        if ($lastGridType !== 'images' && $lastGridType !== 'captions') {
            clearTagsSelected();
        }
    });
</script>

<Images sampleWidth={$sampleSize.width} {textEmbedding} {collection_id} />
