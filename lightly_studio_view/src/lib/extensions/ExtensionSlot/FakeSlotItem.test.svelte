<script lang="ts">
    import type { SlotProps } from '#lib/extensions/index.ts';

    const { sampleId }: SlotProps['sample.details.side-panel'] = $props();
</script>

<span data-testid="fake-slot-item">{sampleId}</span>
