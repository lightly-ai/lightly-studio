<script lang="ts">
    import { Card, CardContent } from '$lib/components';
    import {
        type AnnotationView,
        type CaptionView,
        type TagTable
    } from '$lib/api/lightly_studio_local';
    import SampleHistoryPanel from '$lib/components/SampleHistory/SampleHistoryPanel/SampleHistoryPanel.svelte';
    import { useSampleChangeLog } from '$lib/hooks';
    import { useGlobalStorage } from '$lib/hooks/useGlobalStorage';
    import { type Snippet, untrack } from 'svelte';
    import { shouldRefetchChangeLog, type ChangeLogTrigger } from './shouldRefetchChangeLog';
    import SampleDetailsSidePanelDetails from './SampleDetailsSidePanelDetails/SampleDetailsSidePanelDetails.svelte';
    import SampleDetailsSidePanelTabSwitch from './SampleDetailsSidePanelTabSwitch/SampleDetailsSidePanelTabSwitch.svelte';

    type Props = {
        sample: {
            annotations?: AnnotationView[];
            captions?: CaptionView[];
            sample_id: string;
            tags?: TagTable[];
        };
        onUpdate: () => void;
        annotationsIdsToHide: Set<string>;
        collectionId: string;
        isPanModeEnabled: boolean;
        metadataItem?: Snippet;
    };
    let {
        annotationsIdsToHide = $bindable<Set<string>>(new Set()),
        sample,
        onUpdate,
        collectionId,
        isPanModeEnabled,
        metadataItem
    }: Props = $props();

    const { sampleDetailsSidePanelTab } = useGlobalStorage();
    const { query: changeLogQuery } = useSampleChangeLog(() => ({ sampleId: sample.sample_id }));
    const historyCount = $derived(changeLogQuery.data?.length ?? 0);

    let lastTrigger: ChangeLogTrigger | null = null;
    $effect(() => {
        const trigger: ChangeLogTrigger = {
            sampleId: sample.sample_id,
            annotations: sample.annotations,
            captions: sample.captions,
            tab: $sampleDetailsSidePanelTab
        };
        if (shouldRefetchChangeLog(lastTrigger, trigger)) {
            untrack(() => changeLogQuery.refetch());
        }
        lastTrigger = trigger;
    });
</script>

<Card className="h-full w-full min-w-0">
    <CardContent className="h-full flex flex-col gap-3">
        <SampleDetailsSidePanelTabSwitch {historyCount} />
        <div class="flex min-h-0 flex-1 flex-col overflow-y-auto px-1 dark:[color-scheme:dark]">
            {#if $sampleDetailsSidePanelTab === 'history'}
                <SampleHistoryPanel
                    entries={changeLogQuery.data ?? []}
                    isLoading={changeLogQuery.isPending}
                />
            {/if}
            <!-- Stays mounted: the annotation segment seeds the hidden annotations of each sample. -->
            <div class:hidden={$sampleDetailsSidePanelTab === 'history'}>
                <SampleDetailsSidePanelDetails
                    bind:annotationsIdsToHide
                    {sample}
                    {onUpdate}
                    {collectionId}
                    {isPanModeEnabled}
                    {metadataItem}
                />
            </div>
        </div>
    </CardContent>
</Card>
