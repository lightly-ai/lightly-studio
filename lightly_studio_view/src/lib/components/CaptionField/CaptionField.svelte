<script lang="ts">
    import { untrack } from 'svelte';
    import { page } from '$app/state';
    import { useCaption } from '#lib/hooks/useCaption/useCaption.ts';
    import Check from '@lucide/svelte/icons/check';
    import Trash2 from '@lucide/svelte/icons/trash-2';
    import type { CaptionView } from '#lib/api/lightly_studio_local/index.ts';
    import { Button } from '#lib/components/index.ts';

    const {
        caption: captionProp,
        onDeleteCaption,
        onUpdate
    }: {
        caption: CaptionView;
        onDeleteCaption: () => void;
        onUpdate: () => void;
    } = $props();

    const { isEditingMode } = page.data.globalStorage;

    const sampleId = $derived(captionProp.sample_id);

    const { updateCaptionText } = useCaption(() => ({ sampleId, onUpdate }));

    const caption = $derived(captionProp);

    const savedText = $derived(caption.text ?? '');

    let captionText = $state('');
    let isSaving = $state(false);
    // The caption and its saved text at the last sync. Other text in the input is an unsaved edit.
    let syncedSampleId: string | undefined;
    let syncedText = '';

    $effect(() => {
        if (isSaving) return;
        // Typing must not start a sync, or the input changes while the user types.
        const currentText = untrack(() => captionText);
        const hasUnsavedEdit = currentText !== syncedText && currentText !== savedText;
        const isSameCaption = sampleId === syncedSampleId;
        syncedText = savedText;
        syncedSampleId = sampleId;
        if (isSameCaption && hasUnsavedEdit) return;
        captionText = savedText;
    });

    const canSave = $derived(captionText !== savedText && captionText.trim() !== '');

    const saveCaption = async () => {
        if (!canSave || isSaving) {
            return;
        }
        isSaving = true;
        try {
            await updateCaptionText(captionText);
        } finally {
            isSaving = false;
        }
    };

    const handleKeyDown = (event: KeyboardEvent) => {
        const isNavigationKey =
            ['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(event.key) ||
            event.code === 'Space';
        if (isNavigationKey) {
            event.stopPropagation();
            event.stopImmediatePropagation?.();
        }

        if (event.key === 'Enter' && !event.shiftKey) {
            event.preventDefault();
            saveCaption();
        }
    };

    const preventViewerNavigation = (node: HTMLElement) => {
        const listener = (event: Event) => handleKeyDown(event as KeyboardEvent);
        node.addEventListener('keydown', listener, true);
        return {
            destroy: () => node.removeEventListener('keydown', listener, true)
        };
    };
</script>

<div
    class="mb-2 gap-2 rounded-sm bg-card px-4 py-3 text-left align-baseline text-diffuse-foreground transition-colors"
    data-caption-id={caption.sample_id}
>
    <div class="flex flex-1 flex-col gap-1">
        <div class="text-sm font-medium" data-testid="caption-field">
            {#if $isEditingMode}
                <div class="flex items-center gap-2">
                    <input
                        class="flex h-10 flex-1 rounded-md border border-input bg-background px-3 py-2 text-base ring-offset-background file:border-0 file:bg-transparent file:text-sm file:font-medium placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 md:text-sm"
                        type="text"
                        bind:value={captionText}
                        disabled={isSaving}
                        placeholder="Update caption"
                        use:preventViewerNavigation
                        data-testid="caption-input"
                    />
                    <Button
                        icon={Check}
                        variant="default"
                        ariaLabel="Save caption"
                        isPending={isSaving}
                        buttonProps={{
                            type: 'button',
                            class: 'h-9 w-9 border border-primary disabled:border-input disabled:bg-background disabled:text-muted-foreground',
                            onclick: saveCaption,
                            disabled: !canSave || isSaving,
                            'data-testid': 'save-caption-button'
                        }}
                    />
                    <button
                        type="button"
                        onclick={(e) => {
                            e.stopPropagation();
                            onDeleteCaption();
                        }}
                        data-testid="delete-caption-button"
                    >
                        <Trash2 class="size-6" />
                    </button>
                </div>
            {:else}
                <span class="text-sm">{caption.text}</span>
            {/if}
        </div>
    </div>
</div>
