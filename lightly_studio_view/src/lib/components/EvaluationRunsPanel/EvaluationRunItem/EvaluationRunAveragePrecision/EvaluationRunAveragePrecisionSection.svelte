<script lang="ts">
    import { Typography } from '$lib/components';
    import { useEvaluationRunMetrics } from '$lib/hooks';
    import { classesByAveragePrecision, formatAveragePrecision } from './averagePrecision';

    interface Props {
        datasetId: string;
        evaluationRunId: string;
    }

    const { datasetId, evaluationRunId }: Props = $props();

    const query = useEvaluationRunMetrics(() => ({ datasetId, evaluationRunId }));
    const classes = $derived(classesByAveragePrecision(query.data?.per_class ?? []));
</script>

{#if classes.length > 0}
    <section data-testid="evaluation-run-average-precision">
        <Typography variant="subtitle2" component="h3" className="mb-2">
            Average precision by class
        </Typography>
        <ul class="grid gap-1 text-sm">
            {#each classes as { label, averagePrecision } (label)}
                <li class="flex justify-between gap-2">
                    <span class="min-w-0 truncate">{label}</span>
                    <span class="tabular-nums">{formatAveragePrecision(averagePrecision)}</span>
                </li>
            {/each}
        </ul>
    </section>
{/if}
