<script lang="ts">
    import { QueryClient, setQueryClientContext } from '@tanstack/svelte-query';
    import { untrack, type Component } from 'svelte';

    interface Props {
        /** Calls a hook at component init. */
        setup?: () => unknown;
        /** Component to render with `childProps`. */
        component?: Component<Record<string, unknown>>;
        childProps?: Record<string, unknown>;
        queryClient?: QueryClient;
    }

    const {
        setup,
        component: Child,
        childProps,
        queryClient = new QueryClient()
    }: Props = $props();
    untrack(() => {
        setQueryClientContext(queryClient);
        setup?.();
    });
</script>

{#if Child}
    <Child {...childProps} />
{/if}
