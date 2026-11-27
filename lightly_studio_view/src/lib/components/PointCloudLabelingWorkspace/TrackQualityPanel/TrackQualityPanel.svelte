<script lang="ts">
    import { TimeSeriesPlot } from '$lib/components/TimeSeriesPlot';
    import { WorkspacePanel } from '../WorkspacePanel';
    import { PanelDockToggle, type PanelDock } from '../PanelDockToggle';
    import type { TrackQualitySelection } from './selectTrackQuality';
    import { trackQualityToTimeSeries } from './trackQualityToTimeSeries';

    interface Props {
        selection: TrackQualitySelection;
        currentSeqNumber: number;
        isLoading: boolean;
        isError: boolean;
        dock: PanelDock;
        onDockChange: (dock: PanelDock) => void;
        onHide: () => void;
        onSelectTick: (seqNumber: number) => void;
        onSelectAnnotation: (annotationId: string) => void;
    }

    const {
        selection,
        currentSeqNumber,
        isLoading,
        isError,
        dock,
        onDockChange,
        onHide,
        onSelectTick,
        onSelectAnnotation
    }: Props = $props();

    const series = $derived(
        selection.kind === 'track' && selection.quality
            ? trackQualityToTimeSeries({ track: selection.track, quality: selection.quality })
            : undefined
    );
    const emptyMessage = $derived.by(() => {
        if (selection.kind === 'none') return 'Select a cuboid to see its track.';
        if (selection.kind === 'untracked') return 'The selected cuboid is not part of a track.';
        if (isLoading) return 'Loading track quality…';
        if (isError) return 'Could not load track quality.';
        if (!selection.quality) return 'Track quality is not available yet.';
        if (selection.quality.values.length === 0)
            return 'This track has no drawn cuboids to compare.';
        return undefined;
    });
    const title = $derived.by(() => {
        if (selection.kind !== 'track') return '';
        const {
            annotation_label_name: className,
            object_track_number: trackNumber,
            annotation_source_name: sourceName
        } = selection.track;
        const count = selection.quality?.warnings.length ?? 0;
        const warnings = `${count} ${count === 1 ? 'warning' : 'warnings'}`;
        return `${className} · Track ${trackNumber} · ${sourceName} · ${warnings}`;
    });
    const isSensorFrame = $derived(
        selection.kind === 'track' && selection.quality?.in_world_frame === false
    );

    function selectMarker(markerId: string) {
        const target = series?.targets.get(markerId);
        if (!target) return;
        onSelectTick(target.seqNumber);
        if (target.annotationId) onSelectAnnotation(target.annotationId);
    }
</script>

<WorkspacePanel
    title="Track quality"
    {onHide}
    class="h-full"
    testId="workspace-track-quality-panel"
>
    {#snippet actions()}
        <PanelDockToggle {dock} label="track quality" onChange={onDockChange} />
    {/snippet}
    <div class="scrollbar-thin h-full overflow-y-auto px-3 pb-2">
        {#if emptyMessage || !series}
            <p class="p-4 text-center text-sm text-muted-foreground">{emptyMessage}</p>
        {:else}
            {#if isSensorFrame}
                <p class="pb-2 text-xs text-muted-foreground">Speed is relative to the sensor.</p>
            {/if}
            <TimeSeriesPlot
                {title}
                signals={series.signals}
                groups={series.groups}
                markers={series.markers}
                cursorX={currentSeqNumber}
                formatX={(x) => `Frame ${x + 1}`}
                xMinInterval={1}
                onMarkerClick={(marker) => selectMarker(marker.id)}
                onXClick={onSelectTick}
            />
        {/if}
    </div>
</WorkspacePanel>
