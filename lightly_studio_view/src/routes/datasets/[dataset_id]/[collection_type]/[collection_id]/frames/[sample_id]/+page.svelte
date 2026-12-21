<script lang="ts">
    import { PUBLIC_VIDEOS_FRAMES_MEDIA_URL } from '$env/static/public';
    import type { PageData } from './$types';
    import { type SampleView } from '$lib/api/lightly_studio_local';
    import { getFrameByIdOptions } from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
    import { useQueryClient } from '@tanstack/svelte-query';
    import { createQueryAnnotationsCache } from '$lib/services/maskEditStore';
    import { goto } from '$app/navigation';
    import { routeHelpers } from '$lib/routes';
    import FrameDetailsBreadcrumb from '$lib/components/FrameDetailsBreadcrumb/FrameDetailsBreadcrumb.svelte';
    import { useFrame } from '$lib/hooks/useFrame/useFrame';
    import FrameDetailsSegment from '$lib/components/frames/FrameDetailsSegment/FrameDetailsSegment.svelte';
    import SampleDetailsPanel from '$lib/components/SampleDetails/SampleDetailsPanel.svelte';
    import { SampleDetailsPageContainer } from '$lib/components';
    import MetadataSegment from '$lib/components/MetadataSegment/MetadataSegment.svelte';
    import { page } from '$app/state';
    import ViewVideoButton from '$lib/components/ViewVideoButton/ViewVideoButton.svelte';
    import FrameDetailsNavigation from '$lib/components/FrameDetailsNavigation/FrameDetailsNavigation.svelte';
    import { useTrackSampleInspected } from '$lib/hooks';
    import { isVideoFramesRoute } from '$lib/routes';
    import { toFrameDetailsSample } from './toFrameDetailsSample';
    import { ExtensionSlot } from '$lib/extensions';

    const { data }: { data: PageData } = $props();
    const { collection_id, sampleId } = $derived(data);

    useTrackSampleInspected(() => collection_id, 'video_frame', isVideoFramesRoute);
    const { refetch, videoFrame } = useFrame(() => sampleId);
    const queryClient = useQueryClient();
    const annotationsCache = $derived(
        createQueryAnnotationsCache(
            queryClient,
            getFrameByIdOptions({ path: { sample_id: sampleId } }),
            (frame) => frame.sample.annotations ?? []
        )
    );

    const sample = $derived(videoFrame.data);

    const datasetId = $derived(page.params.dataset_id!);

    const collectionType = $derived(page.params.collection_type!);

    const handleEscape = () => {
        goto(routeHelpers.toFrames(datasetId, collectionType, collection_id));
    };

    const sampleItem = $derived(
        videoFrame.data ? toFrameDetailsSample(videoFrame.data) : undefined
    );
</script>

<SampleDetailsPageContainer>
    {#if sample && sampleItem}
        <SampleDetailsPanel
            dataTestId="video-frame-details"
            collectionId={collection_id}
            {sampleId}
            sampleURL={`${PUBLIC_VIDEOS_FRAMES_MEDIA_URL}/${sample.sample_id}`}
            sample={sampleItem}
            {annotationsCache}
            {refetch}
            {handleEscape}
        >
            {#snippet breadcrumb({ collection: rootCollection })}
                <FrameDetailsBreadcrumb {rootCollection} {sampleId} collectionId={collection_id} />
            {/snippet}

            {#snippet sidePanelHeader()}
                <ExtensionSlot name="sample.details.side-panel" props={{ sampleId }} />
            {/snippet}

            {#snippet metadataValue()}
                {#if videoFrame.data}
                    <FrameDetailsSegment sample={videoFrame.data} />
                    <MetadataSegment
                        metadata_dict={(videoFrame.data.sample as SampleView).metadata_dict}
                    />
                    <ViewVideoButton {datasetId} frame={sample} />
                {/if}
            {/snippet}
            {#snippet children()}
                <FrameDetailsNavigation />
            {/snippet}
        </SampleDetailsPanel>
    {/if}
</SampleDetailsPageContainer>
