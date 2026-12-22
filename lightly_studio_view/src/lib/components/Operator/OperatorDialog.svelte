<script lang="ts">
    import { untrack } from 'svelte';
    import { page } from '$app/state';
    import { toStore } from 'svelte/store';
    import { Button } from '#lib/components/index.ts';
    import * as Dialog from '#lib/components/ui/dialog/index.ts';
    import Loader2 from '@lucide/svelte/icons/loader-circle';
    import {
        executeOperator,
        getOperatorParameters,
        type OperatorResult,
        type RegisteredOperatorMetadata
    } from '#lib/api/lightly_studio_local/index.ts';
    import { toast } from 'svelte-sonner';
    import { createOperatorFromMetadata, type Operator } from '#lib/hooks/index.ts';
    import {
        type ParameterValue,
        type ParameterValues,
        isValueSubmittable,
        buildInitialParameters,
        getParameterConfig
    } from './parameterTypeConfig';
    import {
        useOperatorContext,
        type PageContext
    } from '#lib/hooks/useOperatorContext/useOperatorContext.ts';
    import type { SampleType } from '#lib/api/lightly_studio_local/index.ts';
    import { useTags } from '#lib/hooks/useTags/useTags.ts';
    import { useClearAllFilters } from '#lib/components/ClearAllFiltersButton/index.ts';
    import { isImagesRoute, isVideoFramesRoute, isVideosRoute } from '#lib/routes.ts';
    import { useQueryClient } from '@tanstack/svelte-query';
    import { useOperatorsDialog } from '#lib/hooks/useOperatorsDialog/useOperatorsDialog.ts';

    interface Props {
        operatorMetadata: RegisteredOperatorMetadata | null;
        isOpen: boolean;
        onOpenChange: (open: boolean) => void;
    }

    let { operatorMetadata, isOpen, onOpenChange }: Props = $props();
    let operator: Operator | null = $state(null);
    let isLoadingParameters = $state(false);
    let loadError = $state<string | null>(null);
    let parameters = $state<ParameterValues>({});
    let isExecuting = $state(false);
    let executionError = $state<string | undefined>(undefined);
    let executionSuccess = $state<string | undefined>(undefined);

    const pageContext = toStore(
        () =>
            ({
                routeId: page.route.id,
                collectionId: page.params.collection_id!,
                sampleId: page.params.sampleId || page.params.sample_id || null,
                annotationId: page.params.annotationId || null,
                sampleType: (page.params.collection_type as SampleType) ?? null
            }) satisfies PageContext
    );

    const queryClient = useQueryClient();
    const { setPluginExecuting } = useOperatorsDialog();

    // The dialog stays mounted across navigation, so the hooks are created again whenever the
    // collection or the grid changes.
    const collectionId = $derived(page.params.collection_id!);
    const isImages = $derived(isImagesRoute(page.route.id));
    const isVideos = $derived(isVideosRoute(page.route.id));
    const isVideoFrames = $derived(isVideoFramesRoute(page.route.id));
    const { tagsSelected } = useTags({ collection_id: () => collectionId, autoLoad: false });
    const { scopeLabel, contextFilter } = $derived.by(() => {
        const { hasActiveFilters } = useClearAllFilters({
            collectionId,
            isImages,
            isVideos,
            isVideoFrames
        });
        return useOperatorContext(pageContext, tagsSelected, hasActiveFilters);
    });

    function resetExecutionState() {
        executionError = undefined;
        executionSuccess = undefined;
        isExecuting = false;
    }

    async function loadOperatorDefinition(metadata: RegisteredOperatorMetadata) {
        isLoadingParameters = true;
        loadError = null;
        //TODO (Jonas 12/2025): This might lead to a raise condition, but very unlikely.
        try {
            const response = await getOperatorParameters({
                path: { operator_id: metadata.operator_id }
            });
            if (response.error) {
                throw new Error(String(response.error) || 'Failed to load parameters');
            }

            operator = createOperatorFromMetadata(metadata, response.data ?? []);
            parameters = buildInitialParameters(operator);
            resetExecutionState();
        } catch (error) {
            const message = error instanceof Error ? error.message : String(error);
            loadError = message;
            operator = null;
            parameters = {};
            toast.error('Unable to load operator parameters', { description: message });
        } finally {
            isLoadingParameters = false;
        }
    }

    // Load operator definition and initialize parameters when metadata changes
    $effect(() => {
        if (isOpen && operatorMetadata) {
            loadOperatorDefinition(operatorMetadata);
        }
    });

    let previousIsOpen = $state(untrack(() => isOpen));
    $effect(() => {
        if (!isOpen && previousIsOpen) {
            parameters = operator ? buildInitialParameters(operator) : {};
            resetExecutionState();
        }
        previousIsOpen = isOpen;
    });

    async function handleExecute() {
        const currentCollectionId = $pageContext.collectionId;
        if (!operator || !currentCollectionId || !isFormValid) {
            executionError = !currentCollectionId
                ? 'Collection not available. Please open a collection first.'
                : 'Please fill in all required parameters.';
            return;
        }

        isExecuting = true;
        setPluginExecuting(true);
        executionError = undefined;
        executionSuccess = undefined;

        try {
            const result = await requestExecution(operator.id, currentCollectionId);
            showExecutionResult(result);
        } catch (error) {
            const message = error instanceof Error ? error.message : String(error);
            executionError = message;
            toast.error('Operator execution failed', { description: message });
        } finally {
            isExecuting = false;
            setPluginExecuting(false);
        }
    }

    async function requestExecution(
        operatorId: string,
        collectionId: string
    ): Promise<OperatorResult> {
        const response = await executeOperator({
            path: { operator_id: operatorId },
            body: {
                parameters,
                context: {
                    collection_id: collectionId,
                    ...($contextFilter !== undefined && { context_filter: $contextFilter })
                }
            }
        });
        if (response.error) {
            throw new Error(String(response.error) || 'Execution failed');
        }
        if (!response.data) throw new Error('Operator execution returned no result.');
        return response.data;
    }

    function showExecutionResult(result: OperatorResult) {
        if (result.success) {
            executionSuccess = result.message || 'Execution succeeded.';
            toast.success('Operator executed', { description: executionSuccess });
            queryClient.invalidateQueries();
            return;
        }
        executionError = result.message || 'Execution failed.';
        toast.error('Operator execution failed', { description: executionError });
    }

    const isFormValid = $derived.by(() => {
        if (!operator) return false;
        return operator.parameters.every((param) =>
            isValueSubmittable(parameters[param.name], param)
        );
    });

    function updateParameter(paramName: string, value: ParameterValue) {
        parameters = { ...parameters, [paramName]: value };
    }
</script>

<Dialog.Root open={isOpen} {onOpenChange}>
    <Dialog.Overlay />
    <!-- overflow-x-hidden spells out that only the vertical axis scrolls: leaving it at `visible`
         makes it compute to `auto` because the other axis is not `visible`, which lets a wide
         parameter such as a table scroll the whole dialog sideways instead of scrolling itself. -->
    <Dialog.Content class="max-h-[85vh] overflow-y-auto overflow-x-hidden sm:max-w-md">
        <Dialog.Header>
            <Dialog.Title>
                {operator?.name || operatorMetadata?.name || 'Operator'}
            </Dialog.Title>
            <Dialog.Description class="text-foreground">
                Configure the parameters for this operator and click Execute to run it on
                <strong class="font-semibold text-primary">{$scopeLabel}</strong>.
            </Dialog.Description>
        </Dialog.Header>

        {#if isLoadingParameters}
            <div
                class="flex items-center gap-2 rounded-md border border-dashed border-border p-4 text-sm text-muted-foreground"
            >
                <Loader2 class="size-4 animate-spin" />
                <span>Loading operator parameters…</span>
            </div>
        {:else if loadError}
            <div
                class="rounded-md border border-destructive/30 bg-destructive/10 p-4 text-sm text-destructive-text"
            >
                {loadError}
            </div>
        {:else if operator && operator.parameters}
            <!-- Dialog.Content is a grid, so min-w-0 is what lets this item shrink below its widest
                 parameter's min-content width instead of stretching the dialog past its max-width. -->
            <div class="min-w-0 space-y-4">
                {#each operator.parameters as param}
                    {@const config = getParameterConfig(param.type, param.columns)}
                    {@const required = param.required ?? true}
                    <!-- Mirrors isFormValid: whatever blocks Execute is what the control must show,
                         including an optional table holding an incomplete row. -->
                    {@const isMissing = !isValueSubmittable(parameters[param.name], param)}

                    <config.component
                        name={param.name}
                        value={parameters[param.name] ?? ''}
                        {required}
                        {isMissing}
                        description={param.description}
                        onUpdate={(value) => updateParameter(param.name, value)}
                        {...config.props}
                    />
                {/each}

                {#if operator.parameters.length === 0}
                    <p class="text-sm text-muted-foreground">
                        This operator does not require any parameters. Click Execute to run it.
                    </p>
                {/if}

                {#if executionError}
                    <div class="text-sm text-destructive-text">Error: {executionError}</div>
                {/if}
                {#if executionSuccess}
                    <div class="text-sm text-emerald-600">{executionSuccess}</div>
                {/if}
            </div>

            <Dialog.Footer class="flex justify-end space-x-2">
                <Button variant="outline" buttonProps={{ onclick: () => onOpenChange(false) }}>
                    {executionSuccess ? 'Close' : 'Cancel'}
                </Button>
                {#if !executionSuccess}
                    <Button
                        variant="default"
                        isPending={isExecuting}
                        buttonProps={{
                            onclick: handleExecute,
                            disabled: !isFormValid || isExecuting
                        }}
                    >
                        {isExecuting ? 'Executing...' : 'Execute'}
                    </Button>
                {/if}
            </Dialog.Footer>
        {:else}
            <div class="p-4">
                <p class="text-muted-foreground">
                    No operator selected or operator has no parameters.
                </p>
            </div>
        {/if}
    </Dialog.Content>
</Dialog.Root>
