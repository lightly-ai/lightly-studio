<script lang="ts">
    import type { ComponentProps } from 'svelte';
    import Loader2 from '@lucide/svelte/icons/loader-2';
    import { AnnotationClassSelect } from '#lib/components/SampleDetails/AnnotationClassSelect/index.ts';
    import {
        AnnotationToolPopUp,
        SaveAsToggle,
        SaveButtons
    } from '#lib/components/SampleDetails/AnnotationToolPopUp/index.ts';

    type SaveAs = ComponentProps<typeof SaveAsToggle>['saveAs'];

    interface Props {
        collectionId: string;
        saveAs: SaveAs;
        onSaveAsChange: (saveAs: SaveAs) => void;
        annotationClass?: string | null;
        onAnnotationClassChange: (value: string) => void;
        canSave: boolean;
        isSaving?: boolean;
        isPending: boolean;
        needsPositivePoint: boolean;
        // Clicks refine only a point selection. After a box, a click starts a new selection.
        hasPoints: boolean;
        onSave: () => void;
        onClear: () => void;
    }

    let {
        collectionId,
        saveAs,
        onSaveAsChange,
        annotationClass,
        onAnnotationClassChange,
        canSave,
        isSaving = false,
        isPending,
        needsPositivePoint,
        hasPoints,
        onSave,
        onClear
    }: Props = $props();
</script>

<AnnotationToolPopUp title="Select object">
    {#if isPending}
        <p class="flex items-center gap-1.5 text-xs text-muted-foreground">
            <Loader2 class="size-4 animate-spin" />
            Loading the preview...
        </p>
    {:else if needsPositivePoint}
        <p class="text-xs text-muted-foreground">Click the object to add a point first.</p>
    {:else}
        <p class="text-xs text-muted-foreground">
            {hasPoints
                ? 'Click to include more of the object. Shift-click to exclude.'
                : 'Click an object or drag a box around it.'}
        </p>
    {/if}

    {#snippet saveControls()}
        <AnnotationClassSelect
            {collectionId}
            value={annotationClass}
            onChange={onAnnotationClassChange}
            className="h-8"
        />
        <SaveAsToggle {saveAs} {onSaveAsChange} />
        <SaveButtons
            subtleReset
            saveLabel={`Save ${saveAs}`}
            {canSave}
            {isSaving}
            {onSave}
            {onClear}
        />
    {/snippet}
</AnnotationToolPopUp>
