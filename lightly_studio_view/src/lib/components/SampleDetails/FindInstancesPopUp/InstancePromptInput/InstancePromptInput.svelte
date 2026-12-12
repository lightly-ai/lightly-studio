<script lang="ts">
    import { onMount } from 'svelte';
    import Loader2 from '@lucide/svelte/icons/loader-2';
    import Plus from '@lucide/svelte/icons/plus';
    import { Button } from '$lib/components/ui/button';
    import { Input } from '$lib/components/ui/input';
    import type { useFindInstances } from '$lib/components/SampleDetails/FindInstancesOverlay/useFindInstances.svelte';

    interface Props {
        prompt: string;
        onPromptChange: (prompt: string) => void;
        isDrawingBox: boolean;
        onDrawBoxChange: (isDrawingBox: boolean) => void;
        instances: ReturnType<typeof useFindInstances>;
    }

    let { prompt, onPromptChange, isDrawingBox, onDrawBoxChange, instances }: Props = $props();

    const promptId = $props.id();
    let input = $state<HTMLInputElement | null>(null);
    onMount(() => input?.focus());

    const findObjects = () => {
        if (isDrawingBox) onDrawBoxChange(false);
        void instances.generate();
    };

    const onKeydown = (event: KeyboardEvent) => {
        // Enter also confirms an input method candidate, which must not start a search.
        // Safari sends that Enter with isComposing false and keyCode 229.
        const isComposing = event.isComposing || event.keyCode === 229;
        if (event.key !== 'Enter' || isComposing || !instances.canGenerate) return;
        findObjects();
    };
</script>

<label for={promptId} class="text-sm font-medium">What do you want to find?</label>
<div class="flex items-center gap-1.5">
    <Input
        class="h-8"
        wrapperClass="min-w-0 flex-1"
        id={promptId}
        bind:ref={input}
        placeholder="e.g. cow"
        value={prompt}
        oninput={(event) => onPromptChange(event.currentTarget.value)}
        onkeydown={onKeydown}
    />
    <Button
        variant={instances.predictions.length ? 'outline' : 'default'}
        size="sm"
        class="h-8 shrink-0"
        disabled={!instances.canGenerate}
        onclick={findObjects}
    >
        {#if instances.isGenerating}
            <Loader2 class="animate-spin" /> Finding…
        {:else}
            Find
        {/if}
    </Button>
</div>

<div class="flex items-center justify-between gap-1">
    {#if isDrawingBox}
        <span role="status" class="text-xs text-muted-foreground">
            Drag over the area to search.
        </span>
    {/if}
    <Button
        variant="ghost"
        size="sm"
        class="h-7 px-1.5 text-xs"
        disabled={instances.isSaving || instances.isGenerating}
        onclick={() => onDrawBoxChange(!isDrawingBox)}
    >
        {#if isDrawingBox}
            Cancel
        {:else}
            {#if !instances.searchArea}<Plus class="size-3.5" />{/if}
            {instances.searchArea ? 'Change search area' : 'Set search area'}
        {/if}
    </Button>
    {#if instances.searchArea && !isDrawingBox}
        <Button
            variant="ghost"
            size="sm"
            class="h-7 px-1.5 text-xs"
            disabled={instances.isSaving}
            onclick={() => instances.setSearchArea(null)}
        >
            Clear area
        </Button>
    {/if}
</div>
