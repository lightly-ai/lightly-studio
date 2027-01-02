<script lang="ts">
    import type { SlotProps } from '#lib/extensions/index.ts';

    const { sampleId, pageSampleIds, width }: SlotProps['sample.grid.item'] = $props();
</script>

<button
    data-testid="fake-grid-item"
    data-page-sample-ids={pageSampleIds.join(',')}
    data-width={width}
>
    {sampleId}
</button>
