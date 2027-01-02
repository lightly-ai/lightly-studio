<script lang="ts">
    import ArrowLeft from '@lucide/svelte/icons/arrow-left';
    import Plus from '@lucide/svelte/icons/plus';
    import X from '@lucide/svelte/icons/x';
    import { Button, PanelTitleBar, Spinner, Typography } from '#lib/components/index.ts';
    import { hasMinimumRole, useAuth, usePostHog } from '#lib/hooks/index.ts';

    import EvaluationRunItem from './EvaluationRunItem/EvaluationRunItem.svelte';
    import TriggerEvaluationDialog from './TriggerEvaluationDialog/TriggerEvaluationDialog.svelte';
    import CompareRunsButton from './CompareRunsButton/CompareRunsButton.svelte';
    import { isComparableTaskType } from '#lib/components/EvaluationComparison/index.ts';
    import { type EvaluationRunView } from '#lib/api/lightly_studio_local/index.ts';

    interface Props {
        /** Invoked when the user clicks the close button in the panel header. */
        onClose: () => void;
        /** Runs to render. When empty and not loading/errored, the empty state is shown. */
        evaluationRuns: EvaluationRunView[];
        /** Shows a spinner instead of the list. Takes precedence over `error` and `evaluationRuns`. */
        isLoading?: boolean;
        /** Error message to display in place of the list. Ignored while `isLoading` is true. */
        error?: string;
        /** Dataset the runs belong to. When set with `collectionId`, enables the trigger dialog. */
        datasetId?: string;
        /** Collection (active view) to evaluate on. Required to enable the trigger dialog. */
        collectionId?: string;
        /** Opens the comparison of the given runs. Enables run selection when set. */
        onCompare?: (runIds: string[]) => void;
    }

    const {
        onClose,
        evaluationRuns,
        isLoading = false,
        error,
        datasetId,
        collectionId,
        onCompare
    }: Props = $props();

    const { trackEvent } = usePostHog();

    const { user } = useAuth();
    // Evaluation writes are editor-only in enterprise. Without a role (OSS) they are allowed.
    const canTrigger = $derived(
        !!datasetId && !!collectionId && hasMinimumRole(user?.role, 'editor')
    );
    let dialogOpen = $state(false);

    let expandedRunId = $state<string | null>(null);
    const expandedRun = $derived(
        expandedRunId ? (evaluationRuns.find((run) => run.id === expandedRunId) ?? null) : null
    );
    const visibleRuns = $derived(expandedRun ? [expandedRun] : evaluationRuns);
    // Comparing runs only reads data, so viewers can compare too.
    const showCompare = $derived(!!onCompare && !expandedRun);
    const toggleExpand = (runId: string) => {
        if (expandedRunId !== runId && collectionId) {
            trackEvent('model_evaluation_opened', {
                collection_id: collectionId,
                evaluation_run_id: runId
            });
        }
        expandedRunId = expandedRunId === runId ? null : runId;
    };
    const collapseExpanded = () => {
        expandedRunId = null;
    };

    let compareRunIds = $state<string[]>([]);
    const compareRuns = $derived(evaluationRuns.filter((run) => compareRunIds.includes(run.id)));
    const setCompareChecked = (runId: string, checked: boolean) => {
        compareRunIds = checked
            ? [...compareRunIds, runId]
            : compareRunIds.filter((id) => id !== runId);
    };
    const compare = (runIds: string[]) => {
        trackEvent('model_evaluation_compared', {
            collection_id: collectionId,
            run_count: runIds.length,
            task_type: compareRuns[0]?.task_type
        });
        onCompare?.(runIds);
    };
</script>

<div
    class="flex min-h-0 flex-1 flex-col rounded-panel bg-card p-4"
    data-testid="evaluation-runs-panel"
>
    <PanelTitleBar title="Evaluations" class="mb-5">
        {#snippet leading()}
            {#if expandedRun}
                <Button
                    variant="ghost"
                    icon={ArrowLeft}
                    ariaLabel="Back to all evaluation runs"
                    buttonProps={{
                        size: 'icon',
                        onclick: collapseExpanded,
                        class: 'h-8 w-8',
                        'data-testid': 'evaluation-runs-back-button'
                    }}
                />
            {/if}
        {/snippet}
        {#snippet actions()}
            <Button
                variant="ghost"
                icon={X}
                ariaLabel="Close evaluations panel"
                buttonProps={{
                    size: 'icon',
                    onclick: onClose,
                    class: 'h-8 w-8',
                    'data-testid': 'evaluation-runs-close-button'
                }}
            />
        {/snippet}
    </PanelTitleBar>

    {#if canTrigger || showCompare}
        <div class="mb-4 flex items-center gap-2">
            {#if canTrigger}
                <Button
                    variant="default"
                    icon={Plus}
                    buttonProps={{
                        size: 'sm',
                        onclick: () => (dialogOpen = true),
                        'data-testid': 'evaluation-runs-add-button'
                    }}
                >
                    New evaluation
                </Button>
            {/if}
            {#if showCompare}
                <CompareRunsButton selectedRuns={compareRuns} onCompare={compare} />
            {/if}
        </div>
    {/if}
    <div class="flex min-h-0 flex-1 flex-col overflow-y-auto dark:[color-scheme:dark]">
        {#if isLoading}
            <div class="flex flex-1 items-center justify-center p-8">
                <Spinner size="medium" align="center" />
            </div>
        {:else if error}
            <div class="flex flex-1 items-center justify-center p-8">
                <Typography variant="body2" className="text-red-500">
                    Error loading evaluations:
                    {error}
                </Typography>
            </div>
        {:else if evaluationRuns.length === 0}
            <div
                class="flex flex-1 items-center justify-center p-8"
                data-testid="evaluation-runs-empty"
            >
                <div class="text-center">
                    <Typography variant="body1">No evaluations yet</Typography>
                    <Typography variant="body2" className="mt-1 text-muted-foreground">
                        Find mistakes by comparing predictions with your reference annotations.
                    </Typography>
                </div>
            </div>
        {:else}
            <ul class="flex flex-col gap-2" data-testid="evaluation-runs-list">
                {#each visibleRuns as run (run.id)}
                    <EvaluationRunItem
                        {run}
                        {datasetId}
                        expanded={expandedRunId === run.id}
                        onToggle={() => toggleExpand(run.id)}
                        compareChecked={compareRunIds.includes(run.id)}
                        onCompareCheckedChange={onCompare && isComparableTaskType(run.task_type)
                            ? (checked) => setCompareChecked(run.id, checked)
                            : undefined}
                    />
                {/each}
            </ul>
        {/if}
    </div>

    {#if canTrigger}
        <TriggerEvaluationDialog
            datasetId={datasetId!}
            collectionId={collectionId!}
            open={dialogOpen}
            onOpenChange={(open) => (dialogOpen = open)}
        />
    {/if}
</div>
