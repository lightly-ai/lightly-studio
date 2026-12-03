<script lang="ts">
    import type { EgoMotionView } from '$lib/api/lightly_studio_local/types.gen';
    import { TimeSeriesPlot } from '$lib/components/TimeSeriesPlot';
    import { WorkspacePanel } from '../WorkspacePanel';
    import { PanelDockToggle, type PanelDock } from '../PanelDockToggle';
    import { egoMotionToTimeSeries } from './egoMotionToTimeSeries';

    interface Props {
        egoMotion: EgoMotionView | undefined;
        currentSeqNumber: number;
        isLoading: boolean;
        isError: boolean;
        dock: PanelDock;
        onDockChange: (dock: PanelDock) => void;
        onHide: () => void;
        onSelectTick: (seqNumber: number) => void;
    }

    const {
        egoMotion,
        currentSeqNumber,
        isLoading,
        isError,
        dock,
        onDockChange,
        onHide,
        onSelectTick
    }: Props = $props();

    const series = $derived(egoMotion ? egoMotionToTimeSeries(egoMotion.values) : undefined);
    const emptyMessage = $derived.by(() => {
        if (isLoading) return 'Loading ego motion…';
        if (isError) return 'Could not load ego motion.';
        if (!egoMotion || egoMotion.values.length === 0)
            return 'This sequence has no transforms of a moving frame.';
        return undefined;
    });
    const title = $derived(
        egoMotion ? `${egoMotion.ego_frame_id} in ${egoMotion.world_frame_id}` : ''
    );
</script>

<WorkspacePanel title="Ego motion" {onHide} class="h-full" testId="workspace-ego-motion-panel">
    {#snippet actions()}
        <PanelDockToggle {dock} label="ego motion" onChange={onDockChange} />
    {/snippet}
    <div class="scrollbar-thin h-full overflow-y-auto px-3 pb-2">
        {#if emptyMessage || !series}
            <p class="p-4 text-center text-sm text-muted-foreground">{emptyMessage}</p>
        {:else}
            <TimeSeriesPlot
                {title}
                signals={series.signals}
                groups={series.groups}
                cursorX={currentSeqNumber}
                formatX={(x) => `Frame ${x + 1}`}
                xMinInterval={1}
                onXClick={onSelectTick}
            />
        {/if}
    </div>
</WorkspacePanel>
