<script lang="ts">
    import { getContext } from 'svelte';
    import { POINT_CLOUD_WORKSPACE_CONTEXT_KEY } from './contextKey';
    import { createPointCloudWorkspaceContext } from './createPointCloudWorkspaceContext';
    import type { PointCloudWorkspaceContext } from './types';

    interface Props {
        datasetId: string;
        sequenceId: string;
        onReady: (result: {
            created: PointCloudWorkspaceContext;
            used: PointCloudWorkspaceContext;
        }) => void;
    }

    let { datasetId, sequenceId, onReady }: Props = $props();

    // create then use in the same component: setContext registers it, getContext reads it back.
    const created = createPointCloudWorkspaceContext(() => ({ datasetId, sequenceId }));
    const used = getContext<PointCloudWorkspaceContext>(POINT_CLOUD_WORKSPACE_CONTEXT_KEY);

    $effect(() => {
        onReady({ created, used });
    });
</script>
