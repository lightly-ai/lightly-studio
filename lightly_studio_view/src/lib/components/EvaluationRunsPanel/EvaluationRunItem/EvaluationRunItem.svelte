<script lang="ts">
    import type { EvaluationRunView } from '$lib/api/lightly_studio_local/types.gen';
    import { Typography } from '$lib/components';
    import { Checkbox } from '$lib/components/ui/checkbox';
    import { formatDate } from '$lib/utils';
    import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
    import EvaluationRunSummary from './EvaluationRunSummary/EvaluationRunSummary.svelte';
    import EvaluationRunConfiguration from './EvaluationRunConfiguration/EvaluationRunConfiguration.svelte';
    import { slide } from 'svelte/transition';
    import EvaluationRunConfusionMatrixSection from './EvaluationRunConfusionMatrixSection/EvaluationRunConfusionMatrixSection.svelte';
    import EvaluationRunStaleSection from './EvaluationRunStaleSection/EvaluationRunStaleSection.svelte';
    import EditEvaluationDialog from '../EditEvaluationDialog/EditEvaluationDialog.svelte';
    import DeleteEvaluationRun from '../DeleteEvaluationRun/DeleteEvaluationRun.svelte';
    import { hasMinimumRole, useAuth } from '$lib/hooks';

    let editing = $state(false);
    const duration = 300; // in ms

    interface Props {
        /** The dataset the evaluation run belongs to. Required to enable the recompute action. */
        datasetId?: string;
        /** The evaluation run to display. */
        run: EvaluationRunView;
        /** Whether the details section is expanded. */
        expanded: boolean;
        /** Callback to toggle the expanded state. */
        onToggle: () => void;
        /** Whether the run is selected for comparison. */
        compareChecked?: boolean;
        /** Shows the compare checkbox when set. */
        onCompareCheckedChange?: (checked: boolean) => void;
    }

    const {
        datasetId,
        run,
        expanded,
        onToggle,
        compareChecked = false,
        onCompareCheckedChange
    }: Props = $props();

    const { user } = useAuth();
    // Editing and deleting a run are editor-only in enterprise.
    const canEdit = $derived(!!datasetId && hasMinimumRole(user?.role, 'editor'));
</script>

<li class="relative rounded-md border border-border bg-background">
    {#if onCompareCheckedChange}
        <div class="absolute left-3 top-2.5">
            <Checkbox
                checked={compareChecked}
                onCheckedChange={(checked) => onCompareCheckedChange(checked === true)}
                aria-label={`Select ${run.name} for comparison`}
                data-testid="evaluation-run-compare-checkbox"
            />
        </div>
    {/if}
    <button
        type="button"
        class="block w-full py-2 pr-3 text-left hover:bg-muted/50 {onCompareCheckedChange
            ? 'pl-9'
            : 'pl-3'}"
        onclick={onToggle}
        data-testid={`evaluation-run-item-${run.name}`}
        aria-expanded={expanded}
    >
        <div class="min-w-0 flex-1">
            <div class="flex items-center gap-1.5 pr-8">
                <Typography
                    variant={expanded ? 'subtitle1' : 'subtitle2'}
                    className="truncate"
                    props={{ 'data-testid': 'evaluation-run-name' }}
                >
                    {run.name}
                </Typography>
                {#if run.stale_since !== null}
                    <TriangleAlert
                        class="{expanded
                            ? 'size-4'
                            : 'size-3.5'} shrink-0 text-amber-500 dark:text-amber-400"
                        data-testid="evaluation-run-stale-icon"
                    />
                {/if}
            </div>
            <Typography
                variant="caption"
                className="text-muted-foreground"
                props={{ 'data-testid': 'evaluation-run-date' }}
            >
                {formatDate(run.created_at)}
            </Typography>
            <EvaluationRunSummary
                groundTruth={run.gt_annotation_source}
                predictions={run.pred_annotation_source}
                scopeTagNames={run.scope_tag_names ?? []}
            />
        </div>
    </button>
    {#if canEdit && datasetId}
        <div class="absolute right-1 top-1 text-muted-foreground">
            <DeleteEvaluationRun {datasetId} run={{ id: run.id, name: run.name }} />
        </div>
    {/if}

    {#if expanded}
        <div
            class="space-y-5 border-t border-border px-3 py-3"
            data-testid="evaluation-run-details"
            transition:slide={{ duration }}
        >
            {#if run.stale_since !== null && datasetId}
                <EvaluationRunStaleSection {canEdit} />
            {/if}

            <EvaluationRunConfiguration
                configuration={run.evaluation_run_configuration}
                onEdit={canEdit ? () => (editing = true) : undefined}
            />

            <EvaluationRunConfusionMatrixSection
                datasetId={datasetId ?? ''}
                evaluationRunId={run.id}
            />
        </div>
    {/if}
</li>

{#if editing && canEdit && datasetId}
    <EditEvaluationDialog {datasetId} {run} onClose={() => (editing = false)} />
{/if}
