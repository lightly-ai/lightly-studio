<script lang="ts">
    import { setQueryClientContext, type QueryClient } from '@tanstack/svelte-query';
    import { untrack, type ComponentProps } from 'svelte';
    import AssistedLabelingOverlays from '#lib/components/SampleDetails/AssistedLabelingOverlays/AssistedLabelingOverlays.svelte';
    import { createAnnotationLabelContext } from '#lib/contexts/SampleDetailsAnnotation.svelte.ts';
    import {
        createSampleDetailsToolbarContext,
        type AssistedLabelingStatus
    } from '#lib/contexts/SampleDetailsToolbar.svelte.ts';
    import { useAssistedLabelingTools } from '#lib/hooks/useAssistedLabelingTools/index.ts';
    import AssistedLabelingPopUps from './AssistedLabelingPopUps.svelte';

    interface Props {
        tool: AssistedLabelingStatus;
        queryClient: QueryClient;
        collectionId: string;
        sample: ComponentProps<typeof AssistedLabelingOverlays>['sample'];
        refetch: () => void;
    }

    const { tool, queryClient, collectionId, sample, refetch }: Props = $props();

    setQueryClientContext(untrack(() => queryClient));
    createAnnotationLabelContext();
    const toolbar = createSampleDetailsToolbarContext();
    toolbar.status = untrack(() => tool);
    const assistedLabeling = useAssistedLabelingTools(() => ({
        collectionId,
        sampleId: sample.sampleId,
        refetch
    }));

    /** Does what holding Space does on the sample details page. */
    export function startPan() {
        toolbar.panFrom = toolbar.status;
        toolbar.status = 'drag';
    }

    export function endPan() {
        toolbar.status = toolbar.panFrom ?? 'cursor';
        toolbar.panFrom = undefined;
    }
</script>

<svg>
    <AssistedLabelingOverlays {sample} visibleAnnotations={[]} scale={1} {assistedLabeling} />
</svg>
<AssistedLabelingPopUps {collectionId} {assistedLabeling} />
