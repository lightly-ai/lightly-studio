<script lang="ts">
    import Plus from '@lucide/svelte/icons/plus';
    import X from '@lucide/svelte/icons/x';
    import { Button } from '$lib/components/ui/button';

    interface Props {
        isDrawingBox: boolean;
        onDrawBoxChange: (isDrawingBox: boolean) => void;
        boxCount: number;
        isSaving: boolean;
        isGenerating: boolean;
        onRemoveBox: (index: number) => void;
        onClearBoxes: () => void;
    }

    let {
        isDrawingBox,
        onDrawBoxChange,
        boxCount,
        isSaving,
        isGenerating,
        onRemoveBox,
        onClearBoxes
    }: Props = $props();
</script>

{#if isDrawingBox}
    <div class="flex items-center justify-between gap-1">
        <span role="status" class="text-xs text-muted-foreground">
            Drag around one object to find more like it.
        </span>
        <Button
            variant="ghost"
            size="sm"
            class="h-7 px-1.5 text-xs"
            onclick={() => onDrawBoxChange(false)}
        >
            Cancel
        </Button>
    </div>
{:else}
    <div class="flex flex-col items-start">
        <Button
            variant="ghost"
            size="sm"
            class="h-7 px-1.5 text-xs"
            disabled={isSaving || isGenerating}
            onclick={() => onDrawBoxChange(true)}
        >
            <Plus class="size-3.5" /> Add example box
        </Button>
        <p class="px-1.5 text-xs text-muted-foreground">
            Optional. Box one object to find more like it.
        </p>
    </div>
{/if}

{#if boxCount > 0}
    <div class="flex flex-wrap items-center gap-1">
        {#each { length: boxCount }, index (index)}
            <Button
                variant="outline"
                size="sm"
                class="h-6 gap-1 px-1.5 text-xs"
                aria-label={`Remove example ${index + 1}`}
                disabled={isSaving}
                onclick={() => onRemoveBox(index)}
            >
                Example {index + 1}
                <X class="size-3" />
            </Button>
        {/each}
        <Button
            variant="ghost"
            size="sm"
            class="ml-auto h-6 px-1.5 text-xs"
            disabled={isSaving}
            onclick={onClearBoxes}
        >
            Clear all
        </Button>
    </div>
{/if}
