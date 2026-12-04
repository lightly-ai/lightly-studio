<script lang="ts">
    import { useEvaluationRunMetrics } from '$lib/hooks';
    import {
        SUMMARY_IOU_THRESHOLDS,
        formatAveragePrecision,
        meanAveragePrecisionAtIou
    } from './averagePrecision';

    interface Props {
        datasetId: string;
        evaluationRunId: string;
    }

    const { datasetId, evaluationRunId }: Props = $props();

    const query = useEvaluationRunMetrics(() => ({ datasetId, evaluationRunId }));
    const values = $derived.by(() => {
        const metrics = query.data;
        if (!metrics) return [];
        return [
            { label: 'mAP', value: metrics.mean_average_precision },
            ...SUMMARY_IOU_THRESHOLDS.map((threshold) => ({
                label: `mAP@${Math.round(threshold * 100)}`,
                value: meanAveragePrecisionAtIou(metrics, threshold)
            }))
        ];
    });
</script>

{#if values.length > 0}
    <span
        class="mt-2 flex flex-wrap gap-x-3 text-xs text-muted-foreground"
        data-testid="evaluation-run-map-summary"
    >
        {#each values as { label, value } (label)}
            <span>
                {label}
                <span class="font-medium tabular-nums text-foreground">
                    {formatAveragePrecision(value)}
                </span>
            </span>
        {/each}
    </span>
{/if}
