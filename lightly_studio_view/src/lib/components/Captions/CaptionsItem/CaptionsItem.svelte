<script lang="ts">
    import { toast } from 'svelte-sonner';
    import type {
        CaptionView,
        SampleView,
        VideoView
    } from '#lib/api/lightly_studio_local/index.ts';
    import type { ImageSample } from '#lib/services/types.ts';
    import { SampleType } from '#lib/api/lightly_studio_local/index.ts';
    import { SampleImage } from '#lib/components/index.ts';
    import CaptionField from '#lib/components/CaptionField/CaptionField.svelte';
    import CreateCaptionField from '#lib/components/CaptionField/CreateCaptionField.svelte';
    import { useSettings } from '#lib/hooks/useSettings.ts';
    import { useDeleteCaption } from '#lib/hooks/useDeleteCaption/useDeleteCaption.ts';
    import { useCreateCaption } from '#lib/hooks/useCreateCaption/useCreateCaption.ts';
    import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
    import { addCaptionDeleteToUndoStack } from '#lib/services/addCaptionDeleteToUndoStack.ts';
    import { createQuery } from '@tanstack/svelte-query';
    import {
        getVideoByIdOptions,
        readCollectionOptions
    } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
    import { getGridFrameURL, getGridThumbnailRequestSize } from '#lib/utils/index.ts';
    import VideoItem from '#lib/components/VideoItem/VideoItem.svelte';

    const {
        item,
        onUpdate,
        maxHeight = '100%',
        isCreatingCaption = undefined,
        onCreatingCaptionChange = undefined,
        canStartDraft = true
    }: {
        item: SampleView;
        onUpdate: () => void;
        maxHeight?: string;
        isCreatingCaption?: boolean;
        onCreatingCaptionChange?: (isOpen: boolean) => void;
        canStartDraft?: boolean;
    } = $props();

    const { gridViewSampleRenderingStore, gridViewThumbnailQualityStore } = useSettings();
    const { isEditingMode, addReversibleAction, getHistoryGeneration } = useGlobalStorage();
    const CAPTION_PREVIEW_SIZE = 320;

    let objectFit = $derived($gridViewSampleRenderingStore); // Use store value directly

    // Get collection to determine sample type

    // For captions page, page.data.collection is the CAPTION collection (sample_type: CAPTION),
    // not the parent collection that contains the actual samples (IMAGE or VIDEO)
    // We need to fetch the collection for the sample's collection_id to get the correct sample type
    const sampleCollectionQuery = createQuery(() => ({
        ...readCollectionOptions({
            path: { collection_id: item.collection_id || '' }
        }),
        enabled: () => !!item.collection_id
    }));

    const sampleCollection = $derived(sampleCollectionQuery.data);
    const sampleType = $derived(sampleCollection?.sample_type);

    // Fetch video data if it's a video sample to get the first frame
    const videoQuery = createQuery(() => ({
        ...getVideoByIdOptions({
            path: { sample_id: item.sample_id }
        }),
        enabled: () => sampleType === SampleType.VIDEO
    }));

    const { deleteCaption } = useDeleteCaption();
    const { createCaption } = useCreateCaption();
    const captions = $derived(item.captions as CaptionView[]);

    const onDeleteCaption = async (captionId: string) => {
        const caption = captions.find((c) => c.sample_id === captionId);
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
                    refetch: onUpdate
                });
            }
            toast.success('Caption deleted successfully');
            onUpdate();
        } catch (error) {
            toast.error('Failed to delete caption. Please try again.');
            console.error('Error deleting caption:', error);
        }
    };

    const onCreateCaption = async (sampleId: string, text: string): Promise<boolean> => {
        try {
            await createCaption({ parent_sample_id: sampleId, text });
            toast.success('Caption created successfully');
            onUpdate();
            return true;
        } catch (error) {
            toast.error('Failed to create caption. Please try again.');
            console.error('Error creating caption:', error);
            return false;
        }
    };

    function isImageView(sample: SampleView | ImageSample): sample is ImageSample {
        void sample;
        return sampleType === SampleType.IMAGE;
    }

    function isVideoView(sample: SampleView | VideoView): sample is VideoView {
        void sample;
        return sampleType === SampleType.VIDEO;
    }

    function isFrameView() {
        return sampleType === SampleType.VIDEO_FRAME;
    }
</script>

<article style={`height: ${maxHeight}; max-height: ${maxHeight};`} data-testid="caption-row">
    <div class="h-full border-b border-border-hard">
        <div class="flex h-full min-h-0 flex-row items-center dark:[color-scheme:dark]">
            {#if isVideoView(item)}
                {#if videoQuery.data}
                    <div class="sample-image">
                        <!-- Size will be ignored by sample-image class -->
                        <VideoItem video={videoQuery.data} size={200} showAnnotations={false} />
                    </div>
                {:else if videoQuery.isPending}
                    <div class="sample-image flex items-center justify-center rounded-lg bg-black">
                        <div class="text-white">Loading...</div>
                    </div>
                {:else}
                    <div class="sample-image flex items-center justify-center rounded-lg bg-black">
                        <div class="text-white">No video available</div>
                    </div>
                {/if}
            {:else if isImageView(item)}
                <SampleImage
                    sample={item}
                    {objectFit}
                    thumbnailQuality={$gridViewThumbnailQualityStore}
                    thumbnailWidth={CAPTION_PREVIEW_SIZE}
                    thumbnailHeight={CAPTION_PREVIEW_SIZE}
                />
            {:else if isFrameView()}
                <img
                    src={getGridFrameURL({
                        sampleId: item.sample_id,
                        quality: $gridViewThumbnailQualityStore,
                        renderedWidth: getGridThumbnailRequestSize(
                            CAPTION_PREVIEW_SIZE,
                            globalThis.window?.devicePixelRatio || 1
                        ),
                        renderedHeight: getGridThumbnailRequestSize(
                            CAPTION_PREVIEW_SIZE,
                            globalThis.window?.devicePixelRatio || 1
                        )
                    })}
                    alt={item.sample_id}
                    class="sample-image rounded-lg bg-black"
                    style="--object-fit: {objectFit}"
                    loading="lazy"
                    data-testid="video-frame-image"
                />
            {/if}
            <div class="flex h-full min-w-0 flex-1 flex-col overflow-hidden px-4 py-4">
                <h2 class="mb-2 text-sm font-medium">Captions</h2>
                <div class="min-h-0 flex-1 overflow-y-auto pr-2" data-testid="caption-scroll-area">
                    {#each captions as caption (caption.sample_id)}
                        <CaptionField
                            {caption}
                            onDeleteCaption={() => onDeleteCaption(caption.sample_id)}
                            {onUpdate}
                        />
                    {/each}
                    {#if $isEditingMode}
                        <CreateCaptionField
                            onCreate={(text) => onCreateCaption(item.sample_id, text)}
                            {isCreatingCaption}
                            {onCreatingCaptionChange}
                            {canStartDraft}
                        />
                    {/if}
                </div>
            </div>
        </div>
    </div>
</article>

<style>
    .sample-image {
        width: var(--sample-width);
        height: var(--sample-height);
        object-fit: var(--object-fit);
    }
</style>
