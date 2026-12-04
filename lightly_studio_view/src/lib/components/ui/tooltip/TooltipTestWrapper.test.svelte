<script lang="ts">
    import Tooltip from './tooltip.svelte';

    let { noTriggerRole }: { noTriggerRole: boolean } = $props();
</script>

<Tooltip content="Increase thumbnail size" {noTriggerRole}>
    <button type="button" aria-label="Zoom in">+</button>
</Tooltip>
