<script lang="ts">
    import { trackClassCreatedInPicker } from '#lib/utils/index.ts';
    import { useCanCreateAnnotationClass } from '#lib/hooks/index.ts';
    import { LabelNotFound } from '#lib/components/LabelNotFound/index.ts';
    import * as Dialog from '#lib/components/ui/dialog/index.js';
    import { Button } from '#lib/components/index.ts';
    import { SelectList } from '#lib/components/SelectList/index.ts';
    import type { ComponentProps, Snippet } from 'svelte';
    import type { TrackWithClassNameView } from '#lib/api/lightly_studio_local/index.ts';
    import { TrackSelect } from '#lib/components/TrackSelect/index.ts';
    import { filterTracksByAnnotationClass } from '#lib/components/TrackSelect/filterTracksByAnnotationClass.ts';
    import { useClassDialogForm } from './useClassDialogForm/useClassDialogForm';

    interface Props {
        open: boolean;
        labels: string[];
        onConfirm: (
            label: string,
            track?: { objectTrackId: string | null; isNewTrack: boolean }
        ) => void;
        onCancel: () => void;
        showTrackSelect?: boolean;
        tracks?: TrackWithClassNameView[];
        /** Track IDs already assigned to annotations on the current frame. */
        occupiedTrackIds?: ReadonlySet<string>;
        /** Content below the class list. With it, the list does not open by itself and cover it. */
        extra?: Snippet;
        /** Whether the caller allows to confirm, for example after its extra fields are set. */
        canConfirm?: boolean;
        /** The class selected when the dialog opens. */
        initialLabel?: string;
    }

    let {
        open = $bindable(false),
        labels,
        onConfirm,
        onCancel,
        showTrackSelect = false,
        tracks = [],
        occupiedTrackIds = new Set(),
        extra,
        canConfirm = true,
        initialLabel
    }: Props = $props();

    const canCreateClass = useCanCreateAnnotationClass();

    const items = $derived<ComponentProps<typeof SelectList>['items']>(
        [...new Set(labels)].sort((a, b) => a.localeCompare(b)).map((l) => ({ value: l, label: l }))
    );
    const {
        selectedItem,
        trackValue,
        handleConfirm,
        handleCancel,
        handleOpenChange,
        handleClassSelect,
        handleTrackValueChange,
        handleKeyboardConfirm,
        preselect
    } = useClassDialogForm(() => ({
        onConfirm,
        onCancel,
        showTrackSelect,
        canConfirm,
        onClose: () => {
            open = false;
        }
    }));

    $effect(() => {
        if (open) preselect(initialLabel);
    });

    const availableTracks = $derived(
        filterTracksByAnnotationClass(
            tracks.filter((t) => !occupiedTrackIds.has(t.object_track_id)),
            $selectedItem?.value ?? null
        )
    );
</script>

<Dialog.Root bind:open onOpenChange={handleOpenChange}>
    <Dialog.Content class="max-w-sm">
        <Dialog.Header>
            <Dialog.Title>Select a Class</Dialog.Title>
            <Dialog.Description>
                {canCreateClass
                    ? 'Choose an existing class or type a new one to create it.'
                    : 'Choose an existing class.'}
            </Dialog.Description>
        </Dialog.Header>

        <div class="min-w-0 space-y-1 py-2">
            <SelectList
                onCreate={trackClassCreatedInPicker}
                allowCreate={canCreateClass}
                bind:selectedItem={$selectedItem}
                {items}
                label="Select a class..."
                placeholder={canCreateClass ? 'Search or create a class...' : 'Search a class...'}
                className="w-full"
                autoOpen={!extra}
                autoFocus
                onKeyboardConfirm={handleKeyboardConfirm}
                onSelect={handleClassSelect}
            >
                {#snippet notFound({ inputValue })}
                    <LabelNotFound label={inputValue} allowCreate={canCreateClass} />
                {/snippet}
            </SelectList>
        </div>

        {@render extra?.()}

        {#if showTrackSelect}
            <div class="min-w-0 space-y-1">
                <span class="text-sm font-medium text-muted-foreground">Track</span>
                <TrackSelect
                    tracks={availableTracks}
                    bind:value={$trackValue}
                    className="w-full"
                    onValueChange={handleTrackValueChange}
                />
            </div>
        {/if}

        <Dialog.Footer>
            <Button variant="outline" buttonProps={{ onclick: handleCancel }}>Cancel</Button>
            <Button
                variant="default"
                buttonProps={{ onclick: handleConfirm, disabled: !$selectedItem || !canConfirm }}
            >
                Confirm
            </Button>
        </Dialog.Footer>
    </Dialog.Content>
</Dialog.Root>
