<script lang="ts">
    import type { WrapSlotComponentProps } from '$lib/extensions/slots';
    import { fakeSlotWrapper } from './fakeSlotWrapper.svelte';

    const { sampleId, fallback }: WrapSlotComponentProps<'sample.details.navigation'> = $props();
</script>

<span data-testid="fake-slot-wrapper">{sampleId}</span>
{#if fakeSlotWrapper.rendersFallback}
    {@render fallback(fakeSlotWrapper.hrefs)}
{/if}
