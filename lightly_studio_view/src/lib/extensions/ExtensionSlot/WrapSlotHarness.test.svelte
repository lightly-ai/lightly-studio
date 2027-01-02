<script lang="ts">
    import type { NavigationHrefs } from '#lib/extensions/index.ts';
    import ExtensionSlot from './ExtensionSlot.svelte';
</script>

<ExtensionSlot
    name="sample.details.navigation"
    props={{ sampleId: 'sample-1', toSampleHref: (sampleId) => `/samples/${sampleId}` }}
>
    {#snippet children(hrefs?: NavigationHrefs)}
        <span data-testid="default">{hrefs?.nextHref ?? 'own order'}</span>
    {/snippet}
</ExtensionSlot>
