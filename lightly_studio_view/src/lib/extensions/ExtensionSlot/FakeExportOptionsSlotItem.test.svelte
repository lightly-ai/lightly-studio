<script lang="ts">
    import { onMount } from 'svelte';
    import type { SlotProps } from '#lib/extensions/index.ts';

    const {
        collectionId,
        setRequestQuery
    }: Pick<SlotProps['export.scene-update.options'], 'collectionId' | 'setRequestQuery'> =
        $props();

    onMount(() => setRequestQuery({ extra: 'x' }));
</script>

<span data-testid="fake-export-options">{collectionId}</span>
<button onclick={() => setRequestQuery({ metadata: 'yes' })}>Include metadata</button>
<button onclick={() => setRequestQuery(undefined)}>Clear options</button>
