<script lang="ts">
    import { setQueryClientContext, type QueryClient } from '@tanstack/svelte-query';
    import { untrack } from 'svelte';
    import { useCreateCaption } from './useCreateCaption';

    interface Props {
        client: QueryClient;
        onReady: (createCaption: ReturnType<typeof useCreateCaption>['createCaption']) => void;
    }

    const { client, onReady }: Props = $props();
    setQueryClientContext(untrack(() => client));
    untrack(() => onReady(useCreateCaption().createCaption));
</script>
