<script lang="ts">
    import { registry } from '#lib/extensions/registry.ts';
    import type { SlotProps } from '#lib/extensions/slots.d.ts';
    import ExtensionSlot from '../ExtensionSlot/ExtensionSlot.svelte';

    const { sampleId, pageSampleIds, width }: SlotProps['sample.grid.item'] = $props();
</script>

{#if registry['sample.grid.item']}
    <div
        class="pointer-events-none absolute left-1 right-8 top-1 z-10 flex flex-wrap items-start gap-1"
        data-testid="sample-grid-item-slot"
        inert
    >
        <ExtensionSlot name="sample.grid.item" props={{ sampleId, pageSampleIds, width }} />
    </div>
{/if}
