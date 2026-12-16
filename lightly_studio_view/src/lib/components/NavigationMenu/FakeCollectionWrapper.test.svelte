<script lang="ts">
    import type { WrapSlotComponentProps } from '$lib/extensions';

    const { collectionId, fallback }: WrapSlotComponentProps<'nav.collection'> = $props();
</script>

<span data-testid="fake-collection-wrapper" data-collection-id={collectionId}></span>
{@render fallback('Custom')}
