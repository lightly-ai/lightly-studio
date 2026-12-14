<script lang="ts">
    import { onMount } from 'svelte';
    import Loader2 from '@lucide/svelte/icons/loader-2';
    import { Button } from '$lib/components/ui/button';
    import { Input } from '$lib/components/ui/input';
    import type { useFindInstances } from '$lib/components/SampleDetails/FindInstancesOverlay/useFindInstances.svelte';
    import ExampleBoxControls from '../ExampleBoxControls/ExampleBoxControls.svelte';

    interface Props {
        prompt: string;
        onPromptChange: (prompt: string) => void;
        isDrawingBox: boolean;
        onDrawBoxChange: (isDrawingBox: boolean) => void;
        autofocus?: boolean;
        onAutofocus?: () => void;
        instances: ReturnType<typeof useFindInstances>;
    }

    let {
        prompt,
        onPromptChange,
        isDrawingBox,
        onDrawBoxChange,
        autofocus = false,
        onAutofocus,
        instances
    }: Props = $props();

    const promptId = $props.id();
    let input = $state<HTMLInputElement | null>(null);
    onMount(() => {
        if (!autofocus) return;
        input?.focus();
        onAutofocus?.();
    });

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

<ExampleBoxControls
    {isDrawingBox}
    {onDrawBoxChange}
    boxCount={instances.boxes.length}
    isSaving={instances.isSaving}
    isGenerating={instances.isGenerating}
    onRemoveBox={(index) => instances.removeBox(instances.boxes[index])}
    onClearBoxes={instances.clearBoxes}
/>
