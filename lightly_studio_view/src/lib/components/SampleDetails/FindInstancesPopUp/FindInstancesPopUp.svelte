<script lang="ts">
    import { Button } from '$lib/components/ui/button';
    import type { ComponentProps } from 'svelte';
    import { AnnotationClassSelect } from '$lib/components/SampleDetails/AnnotationClassSelect';
    import {
        AnnotationToolPopUp,
        SaveAsToggle,
        SaveButtons
    } from '$lib/components/SampleDetails/AnnotationToolPopUp';
    import type { useFindInstances } from '$lib/components/SampleDetails/FindInstancesOverlay/useFindInstances.svelte';
    import InstancePromptInput from './InstancePromptInput/InstancePromptInput.svelte';

    type SaveAs = ComponentProps<typeof SaveAsToggle>['saveAs'];

    interface Props {
        collectionId: string;
        prompt: string;
        onPromptChange: (prompt: string) => void;
        annotationClass?: string | null;
        onAnnotationClassChange: (value: string) => void;
        saveAs: SaveAs;
        onSaveAsChange: (saveAs: SaveAs) => void;
        isDrawingBox: boolean;
        onDrawBoxChange: (isDrawingBox: boolean) => void;
        autofocus?: boolean;
        onAutofocus?: () => void;
        // Owned by the parent, so the overlay reads the same boxes and results.
        instances: ReturnType<typeof useFindInstances>;
        onClear: () => void;
    }

    let {
        collectionId,
        prompt,
        onPromptChange,
        annotationClass,
        onAnnotationClassChange,
        saveAs,
        onSaveAsChange,
        isDrawingBox,
        onDrawBoxChange,
        autofocus = false,
        onAutofocus,
        instances,
        onClear
    }: Props = $props();
    const count = $derived(instances.predictions.length);
    const saveLabel = $derived(
        count > 1 ? `Save ${count} ${saveAs === 'mask' ? 'masks' : 'boxes'}` : `Save ${saveAs}`
    );
</script>

<AnnotationToolPopUp title="Find objects">
    <InstancePromptInput
        {prompt}
        {onPromptChange}
        {isDrawingBox}
        {onDrawBoxChange}
        {autofocus}
        {onAutofocus}
        {instances}
    />

    {#if instances.isEmptyResult}
        <p role="status" class="text-sm text-muted-foreground">
            No matches. Try a different description or add an example box.
        </p>
    {/if}
    {#if count > 0 || instances.isSaving}
        <div class="h-px bg-border"></div>
        <AnnotationClassSelect
            {collectionId}
            value={annotationClass}
            onChange={onAnnotationClassChange}
            className="h-8"
        />
        {#if !annotationClass}
            <p class="text-xs text-muted-foreground">Choose an annotation class to save.</p>
        {/if}
        <SaveAsToggle {saveAs} {onSaveAsChange} />
        <SaveButtons
            subtleReset
            {saveLabel}
            canSave={instances.canSave}
            isSaving={instances.isSaving}
            onSave={() => void instances.save()}
            {onClear}
        />
    {:else if instances.isEmptyResult}
        <Button variant="ghost" size="sm" class="h-7 justify-self-end text-xs" onclick={onClear}>
            Reset
        </Button>
    {/if}
</AnnotationToolPopUp>
