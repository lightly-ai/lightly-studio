<script lang="ts">
    import { Button } from '#lib/components/index.ts';
    import * as Dialog from '#lib/components/ui/dialog/index.ts';
    import { useDeleteAnnotationSource } from './useDeleteAnnotationSource.svelte';

    interface Props {
        /** The collection the annotation source belongs to. */
        collectionId: string;
        source: { id: string; name: string; annotationCount: number };
        /** Called when the dialog closes, after a delete or a cancel. */
        onClose: () => void;
        /** Called with the deleted source, after the delete, once the dialog is closed. */
        onDeleted?: (deleted: { sourceId: string; collectionId: string }) => void | Promise<void>;
    }
    const { collectionId, source, onClose, onDeleted }: Props = $props();
    const { mutation, remove } = useDeleteAnnotationSource(() => ({
        collectionId,
        source,
        // Close first, then hand back whatever `onDeleted` starts, so the refresh waits for it.
        // The ids are read before the close, which unmounts this dialog.
        onDeleted: () => {
            const deleted = { sourceId: source.id, collectionId };
            onClose();
            return onDeleted?.(deleted);
        }
    }));
    const countText = $derived(
        `its ${source.annotationCount} annotation${source.annotationCount === 1 ? '' : 's'}`
    );
</script>

<Dialog.Root
    bind:open={
        () => true,
        (value) => {
            if (!value && !mutation.isPending) onClose();
        }
    }
>
    <Dialog.Content>
        <Dialog.Header>
            <Dialog.Title>Delete annotation source?</Dialog.Title>
            <Dialog.Description>
                Delete “{source.name}” and {countText}? This cannot be undone. An annotation source
                that evaluation runs use cannot be deleted. Delete those runs first.
            </Dialog.Description>
        </Dialog.Header>
        <Dialog.Footer>
            <Button
                variant="outline"
                buttonProps={{ disabled: mutation.isPending, onclick: onClose }}
            >
                Cancel
            </Button>
            <Button
                variant="destructive"
                isPending={mutation.isPending}
                buttonProps={{ onclick: remove }}
            >
                {mutation.isPending ? 'Deleting…' : 'Delete'}
            </Button>
        </Dialog.Footer>
    </Dialog.Content>
</Dialog.Root>
