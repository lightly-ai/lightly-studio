<script lang="ts">
    import type { EditLock } from '#lib/hooks/useEditLock/useEditLock.ts';
    import { holdEditLock } from './holdEditLock.svelte';

    interface Props {
        /** The lock that the harness holds. */
        lock: EditLock;
    }

    const { lock }: Props = $props();

    holdEditLock(() => lock);
</script>
