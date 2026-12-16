<script lang="ts">
    import type { EditLock } from '$lib/hooks/useEditLock/useEditLock';
    import { holdEditLock } from './holdEditLock.svelte';

    const { lock }: { lock: EditLock } = $props();

    holdEditLock(() => lock);
</script>
