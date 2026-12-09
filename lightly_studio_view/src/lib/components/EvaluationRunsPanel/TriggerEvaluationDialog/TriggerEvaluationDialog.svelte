<script lang="ts">
    import * as Dialog from '$lib/components/ui/dialog';
    import { Input } from '$lib/components/ui/input';
    import { Label } from '$lib/components/ui/label';
    import Select from '$lib/components/Select/Select.svelte';
    import { Button } from '$lib/components';
    import { useAnnotationCollections } from '$lib/hooks/useAnnotationCollections/useAnnotationCollections';
    import MatchingSettingsFields from './MatchingSettingsFields.svelte';
    import EvaluationScopeField from './EvaluationScopeField/EvaluationScopeField.svelte';
    import { useTags } from '$lib/hooks/useTags/useTags';
    import { useTriggerEvaluation } from './useTriggerEvaluation.svelte';
    import {
        buildEvaluationRunBody,
        canSubmitEvaluation,
        defaultEvaluationRunName,
        hasMatchingSettings,
        sourceMatchesTask,
        type EvaluationTaskType
    } from './TriggerEvaluationDialog.helpers';

    type TaskType = EvaluationTaskType;

    interface Props {
        /** Dataset the run belongs to. */
        datasetId: string;
        /** Collection (active view) the run evaluates on. */
        collectionId: string;
        /** Whether the dialog is open. */
        open: boolean;
        /** Called when the dialog open state changes. */
        onOpenChange: (open: boolean) => void;
    }

    const { datasetId, collectionId, open, onOpenChange }: Props = $props();

    const taskTypeItems: { value: TaskType; label: string }[] = [
        { value: 'object_detection', label: 'Object Detection' },
        { value: 'instance_segmentation', label: 'Instance Segmentation' },
        { value: 'classification', label: 'Classification' },
        { value: 'semantic_segmentation', label: 'Semantic Segmentation' }
    ];

    let taskType = $state<TaskType>('object_detection');
    let gtSource = $state<string | undefined>(undefined);
    let predSource = $state<string | undefined>(undefined);
    let iouThreshold = $state(0.5);
    let classwise = $state(true);
    let computeAveragePrecision = $state(true);
    // Empty means "use the auto-generated default" (shown as the placeholder).
    let name = $state('');

    let scopeTagIds = $state<string[]>([]);
    const { tags } = $derived(useTags({ collection_id: collectionId }));
    const scopeTags = $derived($tags.filter((tag) => scopeTagIds.includes(tag.tag_id)));

    const defaultName = $derived(
        defaultEvaluationRunName(
            taskType,
            undefined,
            scopeTags.map((tag) => tag.name)
        )
    );

    const annotationCollectionsQuery = useAnnotationCollections(() => ({ collectionId }));
    const sources = $derived(annotationCollectionsQuery.data ?? []);

    // Only sources whose annotations match the selected task type are valid
    // (mirrors the backend validator), so the user can't pick an incompatible one.
    const matchingSources = $derived(
        sources.filter((source) => sourceMatchesTask(source.annotation_types ?? [], taskType))
    );
    const hasNoMatchingSources = $derived(matchingSources.length === 0);

    const sourceItems = (excluded: string | undefined) =>
        matchingSources.map((source) => ({
            value: source.name,
            label: source.name,
            disabled: source.name === excluded
        }));

    const onTaskTypeChange = (value: string) => {
        taskType = value as TaskType;
        gtSource = undefined;
        predSource = undefined;
    };

    const { mutation, trigger } = useTriggerEvaluation(() => ({ datasetId }));
    const isSubmitting = $derived(mutation.isPending);

    const sameSource = $derived(!!gtSource && gtSource === predSource);
    const canSubmit = $derived(canSubmitEvaluation({ gtSource, predSource, isSubmitting }));

    const handleSubmit = async (event: SubmitEvent) => {
        event.preventDefault();
        if (!canSubmit) return;
        const ok = await trigger(
            buildEvaluationRunBody({
                taskType,
                gtSource: gtSource!,
                predSource: predSource!,
                collectionId,
                iouThreshold,
                classwise,
                computeAveragePrecision,
                scopeTags,
                name
            })
        );
        if (ok) {
            gtSource = undefined;
            predSource = undefined;
            name = '';
            onOpenChange(false);
        }
    };
</script>

<Dialog.Root {open} {onOpenChange}>
    <Dialog.Portal>
        <Dialog.Overlay />
        <Dialog.Content class="border-border bg-background sm:max-w-[480px]">
            <form onsubmit={handleSubmit} data-testid="trigger-evaluation-form">
                <Dialog.Header>
                    <Dialog.Title class="text-foreground">New evaluation</Dialog.Title>
                    <Dialog.Description class="text-foreground">
                        Find mistakes by comparing predictions with your reference annotations.
                    </Dialog.Description>
                </Dialog.Header>

                <div class="grid gap-4 py-4">
                    <div class="grid gap-2">
                        <Label class="text-foreground">Task to evaluate</Label>
                        <Select
                            items={taskTypeItems}
                            value={taskType}
                            onValueChange={onTaskTypeChange}
                            testId="evaluation-type-select"
                        />
                    </div>

                    <div class="grid gap-2">
                        <Label for="evaluation-run-name" class="text-foreground">Name</Label>
                        <Input
                            id="evaluation-run-name"
                            bind:value={name}
                            placeholder={defaultName}
                            data-testid="evaluation-name-input"
                        />
                    </div>

                    {#if hasNoMatchingSources}
                        <p
                            class="text-sm text-muted-foreground"
                            data-testid="no-matching-sources-warning"
                        >
                            No annotation sources with matching annotations were found for this
                            task.
                        </p>
                    {:else}
                        <div class="grid gap-2">
                            <Label class="text-foreground">Ground truth source</Label>
                            <Select
                                items={sourceItems(predSource)}
                                value={gtSource}
                                placeholder="Select a source"
                                onValueChange={(value) => (gtSource = value)}
                                testId="gt-source-select"
                            />
                        </div>

                        <div class="grid gap-2">
                            <Label class="text-foreground">Prediction source</Label>
                            <Select
                                items={sourceItems(gtSource)}
                                value={predSource}
                                placeholder="Select a source"
                                onValueChange={(value) => (predSource = value)}
                                testId="pred-source-select"
                            />
                        </div>
                    {/if}

                    {#if sameSource}
                        <p class="text-sm text-destructive-text" data-testid="same-source-warning">
                            Ground truth and prediction sources must be different.
                        </p>
                    {/if}

                    <EvaluationScopeField tags={$tags} bind:selectedTagIds={scopeTagIds} />
                    {#if hasMatchingSettings(taskType)}
                        <MatchingSettingsFields
                            bind:iouThreshold
                            bind:classwise
                            bind:computeAveragePrecision
                            showAveragePrecision={taskType === 'object_detection'}
                        />
                    {/if}
                </div>

                <Dialog.Footer>
                    <Button
                        variant="outline"
                        buttonProps={{
                            type: 'button',
                            onclick: () => onOpenChange(false),
                            disabled: isSubmitting,
                            'data-testid': 'trigger-evaluation-cancel'
                        }}
                    >
                        Cancel
                    </Button>
                    <Button
                        variant="default"
                        isPending={isSubmitting}
                        buttonProps={{
                            type: 'submit',
                            disabled: !canSubmit,
                            'data-testid': 'trigger-evaluation-submit'
                        }}
                    >
                        {isSubmitting ? 'Evaluating…' : 'Start evaluation'}
                    </Button>
                </Dialog.Footer>
            </form>
        </Dialog.Content>
    </Dialog.Portal>
</Dialog.Root>
