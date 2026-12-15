<script lang="ts">
    import { onMount } from 'svelte';
    import type { SlotProps } from '$lib/extensions';

    const {
        collectionId,
        setRequestQuery
    }: Pick<SlotProps['export.scene-update.options'], 'collectionId' | 'setRequestQuery'> =
        $props();

    onMount(() => setRequestQuery({ extra: 'x' }));
</script>

<span data-testid="fake-export-options">{collectionId}</span>
