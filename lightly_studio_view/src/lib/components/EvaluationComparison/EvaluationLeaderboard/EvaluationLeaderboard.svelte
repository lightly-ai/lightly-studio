<script lang="ts">
    import { Badge } from '#lib/components/ui/badge/index.ts';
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

    const { runs, columns }: Props = $props();

    const valuesByColumn = $derived(
        columns.map((column) => runs.map((entry) => leaderboardValue(entry.metrics, column)))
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

<table class="w-full text-sm" data-testid="evaluation-leaderboard">
    <thead>
        <tr class="border-b text-left text-muted-foreground">
            <th class="py-2 pr-4 font-medium">Run</th>
            {#each columns as column (column)}
                <th class="px-3 py-2 text-right font-medium">
                    {LEADERBOARD_METRIC_LABELS[column]}
                </th>
            {/each}
        </tr>
    </thead>
    <tbody>
        {#each runs as entry, runIndex (entry.run.id)}
            <tr class="border-b">
                <td class="py-2 pr-4">
                    <div class="flex items-center gap-2 font-medium">
                        {entry.run.name}
                        {#if entry.run.stale_since !== null}
                            <Badge variant="outline">Stale</Badge>
                        {/if}
                    </div>
                    <div class="text-xs text-muted-foreground">
                        {entry.run.gt_annotation_source} vs {entry.run.pred_annotation_source}
                        {#if matchingSummary(entry.run)}
                            · {matchingSummary(entry.run)}
                        {/if}
                    </div>
                </td>
                {#each cellsByRun[runIndex] as cell (cell.column)}
                    <td
                        class={[
                            'px-3 py-2 text-right tabular-nums',
                            { 'font-semibold': cell.isBest }
                        ]}
                        data-best={cell.isBest}
                        title={cell.hint}
                    >
                        {cell.text}
                    </td>
                {/each}
            </tr>
        {/each}
    </tbody>
</table>
