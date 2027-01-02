<script lang="ts">
    import {
        useSampleDetailsToolbarContext,
        type PolygonOutput
    } from '#lib/contexts/SampleDetailsToolbar.svelte.ts';
    import FinishAnnotationButton from '../FinishAnnotationButton/FinishAnnotationButton.svelte';
    import ToolOptionButton from '../ToolOptionButton/ToolOptionButton.svelte';

    interface Props {
        /** The outputs that the view allows. The popup disables the others. */
        allowedOutputs: PolygonOutput[];
    }

    const { allowedOutputs }: Props = $props();

    const OUTPUT_OPTIONS = [
        {
            output: 'polygon',
            label: 'Polygon',
            hint: 'Saves a polygon. You can edit its vertices later.'
        },
        {
            output: 'mask',
            label: 'Mask',
            hint: 'Fills the polygon area into a segmentation mask.'
        }
    ] as const;
    const UNAVAILABLE_OUTPUT_TITLE = 'Not available for this annotation';

    const { context, setPolygonOutput } = useSampleDetailsToolbarContext();

    const activeOption = $derived(
        OUTPUT_OPTIONS.find((option) => option.output === context.polygon.output)
    );
    const isMask = $derived(context.polygon.output === 'mask');
    const isAllowed = (output: PolygonOutput) => allowedOutputs.includes(output);
</script>

<div class="absolute bottom-11 w-full">
    <div
        data-testid="polygon-tool-popup"
        class="pointer-events-auto flex w-full select-none flex-col gap-2 rounded-lg bg-muted p-2 shadow-md"
    >
        <h3 class="text-sm font-semibold text-foreground">Polygon tool</h3>

        <div class="flex flex-col gap-1">
            <span class="text-sm text-muted-foreground">Save as</span>
            <div class="flex overflow-hidden rounded-lg border border-border">
                {#each OUTPUT_OPTIONS as option (option.output)}
                    <ToolOptionButton
                        label={`Save as ${option.label.toLowerCase()}`}
                        title={isAllowed(option.output) ? option.hint : UNAVAILABLE_OUTPUT_TITLE}
                        isActive={context.polygon.output === option.output}
                        disabled={!isAllowed(option.output)}
                        onclick={() => setPolygonOutput(option.output)}
                        class="flex-1"
                    >
                        {option.label}
                    </ToolOptionButton>
                {/each}
            </div>
        </div>
        <p class="text-xs text-muted-foreground">{activeOption?.hint}</p>

        {#if isMask}
            <FinishAnnotationButton />
        {/if}
    </div>
</div>
