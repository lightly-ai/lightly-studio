<script lang="ts">
    import type { SlotProps } from '#lib/extensions/index.ts';

    const { collectionId, namedFilters, setNamedFilter }: SlotProps['grid.filter-panel'] = $props();
</script>

<button
    data-testid="fake-named-filter"
    data-collection-id={collectionId}
    onclick={() => setNamedFilter('parity', ['even'])}
>
    {namedFilters.parity?.join(',') ?? 'no values'}
</button>
