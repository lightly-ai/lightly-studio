<script lang="ts">
    import type { CaptionView } from '#lib/api/lightly_studio_local/index.ts';
    import Segment from '#lib/components/Segment/Segment.svelte';
    import CaptionField from '#lib/components/CaptionField/CaptionField.svelte';
    import CreateCaptionField from '#lib/components/CaptionField/CreateCaptionField.svelte';
    import { useCreateCaption } from '#lib/hooks/useCreateCaption/useCreateCaption.ts';
    import { useDeleteCaption } from '#lib/hooks/useDeleteCaption/useDeleteCaption.ts';
    import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
    import { useCollectionWithChildren } from '#lib/hooks/useCollection/useCollection.ts';
    import { addCaptionDeleteToUndoStack } from '#lib/services/addCaptionDeleteToUndoStack.ts';
    import { page } from '$app/state';
    import { toast } from 'svelte-sonner';
    import useAuth from '#lib/hooks/useAuth/useAuth.ts';
    import { hasMinimumRole } from '#lib/hooks/useAuth/hasMinimumRole.ts';
    import { useEditLock } from '#lib/hooks/index.ts';

    type SampleDetailsCaptionSegmentProps = {
        captions: CaptionView[] | undefined;
        refetch: () => void;
        sampleId: string;
    };

    let { captions, refetch, sampleId }: SampleDetailsCaptionSegmentProps = $props();

    const { isEditingMode, addReversibleAction, getHistoryGeneration } = useGlobalStorage();
    const { user } = useAuth();
    const { isEditLocked } = useEditLock();
    const canEdit = $derived(hasMinimumRole(user?.role, 'labeler') && !$isEditLocked);

    const { deleteCaption } = useDeleteCaption();
    const { createCaption } = useCreateCaption();
    const datasetId = $derived(page.params.dataset_id!);
    const { refetch: refetchRootCollection } = useCollectionWithChildren({
        getCollectionId: () => datasetId
    });

    const handleDeleteCaption = async (captionId: string) => {
        const caption = captions?.find((c) => c.sample_id === captionId);
        if (!caption) return;

        const historyGeneration = getHistoryGeneration();
        try {
            await deleteCaption(captionId);
            // A clear, e.g. on navigation, means that the history belongs to another view.
            if (getHistoryGeneration() === historyGeneration) {
                addCaptionDeleteToUndoStack({
                    text: caption.text ?? '',
                    parentSampleId: caption.parent_sample_id,
                    addReversibleAction,
                    createCaption,
                    deleteCaption,
                    refetch
                });
            }
            toast.success('Caption deleted successfully');
            refetch();
        } catch (error) {
            toast.error('Failed to delete caption. Please try again.');
            console.error('Error deleting caption:', error);
        }
    };

    const onCreateCaption = async (sampleId: string, text: string): Promise<boolean> => {
        try {
            await createCaption({ parent_sample_id: sampleId, text });
            toast.success('Caption created successfully');
            refetch();

            if (!captions?.length) refetchRootCollection();
            return true;
        } catch (error) {
            toast.error('Failed to create caption. Please try again.');
            console.error('Error creating caption:', error);
            return false;
        }
    };
</script>

<Segment title="Captions">
    <div class="flex flex-col gap-3 space-y-4">
        <div class="flex flex-col gap-2">
            {#each captions as CaptionView[] as caption (caption.sample_id)}
                <CaptionField
                    {caption}
                    onDeleteCaption={() => handleDeleteCaption(caption.sample_id)}
                    onUpdate={refetch}
                />
            {/each}
            {#if !captions?.length && !$isEditingMode}
                <p class="text-sm text-muted-foreground" data-testid="empty-state-message">
                    {#if canEdit}
                        No captions. Click <strong>Edit annotations</strong> to add one.
                    {:else}
                        No captions.
                    {/if}
                </p>
            {/if}
            {#if $isEditingMode}
                <CreateCaptionField onCreate={(text) => onCreateCaption(sampleId, text)} />
            {/if}
        </div>
    </div>
</Segment>
