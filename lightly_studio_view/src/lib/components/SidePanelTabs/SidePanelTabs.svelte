<script lang="ts">
    import { cn } from '$lib/utils/shadcn';
    import ChartColumn from '@lucide/svelte/icons/chart-column';
    import ChartNetwork from '@lucide/svelte/icons/chart-network';
    import Gauge from '@lucide/svelte/icons/gauge';
    import SearchCode from '@lucide/svelte/icons/search-code';
    import WandSparkles from '@lucide/svelte/icons/wand-sparkles';
    import { Tooltip } from '$lib/components/ui/tooltip';
    import { useSidePanelTabs } from './useSidePanelTabs';

    interface Props {
        collectionId: string;
        supportsQuery: boolean;
        hasMediaWithEmbeddings: boolean;
        supportsEvaluation: boolean;
        supportsDistribution: boolean;
        supportsSampling?: boolean;
    }
    const {
        collectionId,
        supportsQuery,
        hasMediaWithEmbeddings,
        supportsEvaluation,
        supportsDistribution,
        supportsSampling = false
    }: Props = $props();

    const { activePanel, toggle } = useSidePanelTabs({ getCollectionId: () => collectionId });
</script>

<div class="flex w-14 flex-col gap-2 rounded-panel bg-card p-1.5">
    {#if hasMediaWithEmbeddings}
        <Tooltip
            content="Explore the embedding space"
            position="left"
            triggerClass="w-full"
            class="w-max"
        >
            <button
                class={cn(
                    'flex aspect-square w-full flex-col items-center justify-center gap-0.5 rounded-md p-1.5 text-[10px] font-medium transition-colors',
                    $activePanel === 'embeddingPlot'
                        ? 'bg-primary text-primary-foreground'
                        : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground'
                )}
                data-testid="side-panel-tabs-embed"
                aria-label="Embeddings"
                aria-pressed={$activePanel === 'embeddingPlot'}
                onclick={() => toggle($activePanel, 'embeddingPlot')}
            >
                <ChartNetwork class="size-4" />
                <span>Embed</span>
            </button>
        </Tooltip>
    {/if}
    {#if supportsQuery}
        <Tooltip
            content="Write a query expression to filter your dataset"
            position="left"
            triggerClass="w-full"
            class="w-max"
        >
            <button
                class={cn(
                    'flex aspect-square w-full flex-col items-center justify-center gap-0.5 rounded-md p-1.5 text-[10px] font-medium transition-colors',
                    $activePanel === 'queryEditor'
                        ? 'bg-primary text-primary-foreground'
                        : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground'
                )}
                data-testid="side-panel-tabs-query"
                aria-label="Query"
                aria-pressed={$activePanel === 'queryEditor'}
                onclick={() => toggle($activePanel, 'queryEditor')}
            >
                <SearchCode class="size-4" />
                <span>Query</span>
            </button>
        </Tooltip>
    {/if}
    {#if supportsSampling}
        <Tooltip
            content="Open the sampling wizard"
            noTriggerRole
            position="left"
            triggerClass="w-full"
            class="w-max"
        >
            <button
                class={cn(
                    'flex aspect-square w-full flex-col items-center justify-center gap-0.5 rounded-md p-1.5 text-[10px] font-medium transition-colors',
                    $activePanel === 'sampling'
                        ? 'bg-primary text-primary-foreground'
                        : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground'
                )}
                data-testid="side-panel-tabs-sampling"
                aria-label="Sampling wizard"
                aria-pressed={$activePanel === 'sampling'}
                onclick={() => toggle($activePanel, 'sampling')}
            >
                <WandSparkles class="size-4" />
                <span>Sample</span>
            </button>
        </Tooltip>
    {/if}
    {#if supportsEvaluation}
        <Tooltip
            content="Review evaluation run results"
            position="left"
            triggerClass="w-full"
            class="w-max"
        >
            <button
                class={cn(
                    'flex aspect-square w-full flex-col items-center justify-center gap-0.5 rounded-md p-1.5 text-[10px] font-medium transition-colors',
                    $activePanel === 'evaluationRuns'
                        ? 'bg-primary text-primary-foreground'
                        : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground'
                )}
                data-testid="side-panel-tabs-eval"
                aria-label="Evaluation"
                aria-pressed={$activePanel === 'evaluationRuns'}
                onclick={() => toggle($activePanel, 'evaluationRuns')}
            >
                <Gauge class="size-4" />
                <span>Eval</span>
            </button>
        </Tooltip>
    {/if}
    {#if supportsDistribution}
        <Tooltip
            content="View dataset distribution"
            position="left"
            triggerClass="w-full"
            class="w-max"
        >
            <button
                class={cn(
                    'flex aspect-square w-full flex-col items-center justify-center gap-0.5 rounded-md p-1.5 text-[10px] font-medium transition-colors',
                    $activePanel === 'distribution'
                        ? 'bg-primary text-primary-foreground'
                        : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground'
                )}
                data-testid="side-panel-tabs-distribution"
                aria-label="Distribution"
                aria-pressed={$activePanel === 'distribution'}
                onclick={() => toggle($activePanel, 'distribution')}
            >
                <ChartColumn class="size-4" />
                <span>Distr</span>
            </button>
        </Tooltip>
    {/if}
</div>
