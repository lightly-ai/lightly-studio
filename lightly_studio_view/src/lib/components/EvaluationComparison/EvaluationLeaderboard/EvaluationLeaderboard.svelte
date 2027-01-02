<script lang="ts">
    import { Badge } from '#lib/components/ui/badge/index.ts';
    import * as Table from '#lib/components/ui/table/index.ts';
    import { cn } from '#lib/utils/index.ts';
    import {
        AVERAGE_PRECISION_METRICS,
        LEADERBOARD_METRIC_LABELS,
        bestIndices,
        formatMetricValue,
        leaderboardValue,
        matchingSummary,
        type ComparedRun,
        type LeaderboardMetric
    } from '../EvaluationComparison.helpers';

    interface Props {
        /** Runs in display order. */
        runs: ComparedRun[];
        columns: LeaderboardMetric[];
    }

    const UNKNOWN_SOURCE = 'Unknown';

    const { runs, columns }: Props = $props();

    const valuesByColumn = $derived(
        columns.map((column) => runs.map((entry) => leaderboardValue(entry.metrics, column)))
    );
    const matchingByRun = $derived(
        runs.map(({ run }) => matchingSummary(run.evaluation_run_configuration))
    );
    const bestByColumn = $derived(valuesByColumn.map((values) => bestIndices(values)));
    const cellsByRun = $derived(
        runs.map((_, runIndex) =>
            columns.map((column, columnIndex) => {
                const value = valuesByColumn[columnIndex][runIndex];
                return {
                    column,
                    text: formatMetricValue(value),
                    isBest: bestByColumn[columnIndex].includes(runIndex),
                    hint: missingHint(column, value)
                };
            })
        )
    );

    function missingHint(column: LeaderboardMetric, value: number | null): string | undefined {
        return value === null && AVERAGE_PRECISION_METRICS.includes(column)
            ? 'The run has no average precision'
            : undefined;
    }
</script>

<Table.Root data-testid="evaluation-leaderboard">
    <Table.Header>
        <Table.Row>
            <Table.Head>Run</Table.Head>
            {#each columns as column (column)}
                <Table.Head class="text-right">{LEADERBOARD_METRIC_LABELS[column]}</Table.Head>
            {/each}
        </Table.Row>
    </Table.Header>
    <Table.Body>
        {#each runs as entry, runIndex (entry.run.id)}
            <Table.Row>
                <Table.Cell class="py-2">
                    <div class="flex items-center gap-2 font-medium">
                        {entry.run.name}
                        {#if entry.run.stale_since !== null}
                            <Badge variant="outline">Stale</Badge>
                        {/if}
                    </div>
                    <div class="text-xs text-muted-foreground">
                        {entry.run.gt_annotation_source ?? UNKNOWN_SOURCE} vs
                        {entry.run.pred_annotation_source ?? UNKNOWN_SOURCE}
                        {#if matchingByRun[runIndex]}
                            · {matchingByRun[runIndex]}
                        {/if}
                    </div>
                </Table.Cell>
                {#each cellsByRun[runIndex] as cell (cell.column)}
                    <Table.Cell
                        class={cn('py-2 text-right tabular-nums', cell.isBest && 'font-semibold')}
                        data-best={cell.isBest}
                        title={cell.hint}
                    >
                        {cell.text}
                    </Table.Cell>
                {/each}
            </Table.Row>
        {/each}
    </Table.Body>
</Table.Root>
