<script lang="ts">
    import Tooltip from './tooltip.svelte';

    let { noTriggerRole, content }: { noTriggerRole: boolean; content: string } = $props();
</script>

<Tooltip {content} {noTriggerRole}>
    {#if noTriggerRole}
        <button type="button" aria-label="Zoom in">+</button>
    {:else}
        <span>Thumbnail size</span>
    {/if}
</Tooltip>
