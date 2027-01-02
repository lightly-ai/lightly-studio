<script lang="ts">
    import type { SlotProps } from '#lib/extensions/index.ts';

    const { sampleId, toSampleHref }: SlotProps['sample.details.header-actions'] = $props();
</script>

<span data-testid="fake-header-actions-item" data-href={toSampleHref('x')}>{sampleId}</span>
