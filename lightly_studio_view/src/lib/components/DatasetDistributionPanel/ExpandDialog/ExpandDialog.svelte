<script lang="ts">
    import DistributionPlotContainer from '../DistributionPlotContainer/DistributionPlotContainer.svelte';
    import * as Dialog from '#lib/components/ui/dialog/index.ts';
    import {
        BarChart,
        type CategoryCount,
        type CategoryCountSeries
    } from '#lib/components/BarChart/index.ts';
    import DistributionConfigDialog from '../DistributionConfigDialog/DistributionConfigDialog.svelte';
    import PanelHeader from '../PanelHeader/PanelHeader.svelte';
    import { selectVisibleCounts } from '../selectVisibleCounts';
    import { selectCategoricalCounts, selectCategoricalSeries } from '../selectCategoricalCounts';
    import { prepareVisibleSeries } from './prepareVisibleSeries';
    import type { DistributionConfig, DistributionSortOption } from '../types';
    import { DISTRIBUTION_SORT_LABELS } from '../types';

    interface Props {
        loading?: boolean;
        /** Two-way bound flag controlling dialog visibility. */
        open: boolean;
        /** Full class counts; the dialog applies `config` itself. */
        data: CategoryCount[];
        /** Optional comparison series rendered on the shared class axis. */
        series?: CategoryCountSeries[];
        /** The applied view config, shared with the panel. */
        config: DistributionConfig;
        /** Noun for the header summary (e.g. 'annotations', 'samples'). */
        valueNoun?: string;
        categoryNoun?: string;
        categoryNounPlural?: string;
        sortLabels?: Record<DistributionSortOption, string>;
        showCountMode?: boolean;
        aggregateOther?: boolean;
        /** Invoked when the user applies a new config from the expanded view. */
        onConfigChange: (config: DistributionConfig) => void;
        onBarClick?: (item: CategoryCount) => void;
    }

    let {
        open = $bindable(),
        loading = false,
        data,
        series = [],
        config,
        valueNoun = 'annotations',
        categoryNoun = 'class',
        categoryNounPlural = 'classes',
        sortLabels = DISTRIBUTION_SORT_LABELS,
        showCountMode = true,
        aggregateOther = false,
        onConfigChange,
        onBarClick
    }: Props = $props();

    let configDialogOpen = $state(false);
    // Measured height of the chart viewport; drives the chart's height budget and
    // tracks container resizes (bind:clientHeight is backed by a ResizeObserver).
    let chartHeight = $state(0);
    let clientWidth = $state(0);

    const selected = $derived(selectVisibleCounts(data, config));
    const visible = $derived(aggregateOther ? selectCategoricalCounts(data, config) : selected);
    const visibleLabels = $derived(new Set(visible.map((item) => item.label)));
    const visibleSeries = $derived(
        aggregateOther
            ? selectCategoricalSeries(series, visible, config.mode === 'topN')
            : prepareVisibleSeries(series, visibleLabels)
    );
    const totalCount = $derived(data.reduce((sum, item) => sum + item.count, 0));
    const configurationItems = $derived(
        data.map((item) => ({ value: item.id ?? item.label, label: item.label }))
    );
</script>

<Dialog.Root bind:open>
    <Dialog.Content class="flex h-[92vh] max-w-[94vw] flex-col sm:max-w-[94vw]">
        <Dialog.Header>
            <Dialog.Title>Distribution</Dialog.Title>
            <Dialog.Description>
                Hover a bar for the full {categoryNoun} name, number, and percentage
            </Dialog.Description>
        </Dialog.Header>
        <PanelHeader
            {config}
            classCount={data.length}
            visibleClassCount={selected.length}
            totalCount={series.length === 0 ? totalCount : undefined}
            seriesCount={series.length || undefined}
            {valueNoun}
            {categoryNoun}
            {categoryNounPlural}
            {sortLabels}
            valueMode={config.valueMode}
            onConfigure={() => (configDialogOpen = true)}
            onValueModeChange={(valueMode) => onConfigChange({ ...config, valueMode })}
            onShowAll={() => onConfigChange({ ...config, mode: 'topN', n: data.length })}
            onToggleOrientation={() =>
                onConfigChange({
                    ...config,
                    orientation: config.orientation === 'horizontal' ? 'vertical' : 'horizontal'
                })}
            testIdPrefix="dataset-distribution-expanded"
        />
        <DistributionPlotContainer {loading}>
            <div
                class="min-h-0 flex-1 overflow-y-auto dark:[color-scheme:dark]"
                bind:clientHeight={chartHeight}
            >
                <BarChart
                    data={visible}
                    orientation={config.orientation}
                    maxHeightPx={chartHeight || undefined}
                    maxWidthPx={clientWidth || undefined}
                    {totalCount}
                    series={visibleSeries}
                    valueMode={config.valueMode}
                    {onBarClick}
                    gridTopPx={4}
                />
            </div>
        </DistributionPlotContainer>
    </Dialog.Content>
</Dialog.Root>

<DistributionConfigDialog
    bind:open={configDialogOpen}
    allClasses={data.map((item) => item.label)}
    items={configurationItems}
    {config}
    {showCountMode}
    itemNoun={categoryNoun}
    itemNounPlural={categoryNounPlural}
    {sortLabels}
    onApply={onConfigChange}
/>
