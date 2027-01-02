<script lang="ts">
    import { goto } from '$app/navigation';
    import { routeHelpers } from '#lib/routes.ts';
    import { type Snippet } from 'svelte';
    import { getImageURLById } from '#lib/utils/index.ts';
    import { useImage } from '#lib/hooks/useImage/useImage.ts';
    import { useEndEditModeWhenLeavingUneditableSample } from '#lib/hooks/index.ts';
    import type { Collection } from '#lib/services/types.ts';
    import SampleDetailsPanel from './SampleDetailsPanel.svelte';
    import SampleMetadata from '../SampleMetadata/SampleMetadata.svelte';
    import SampleDetailsBreadcrumb from './SampleDetailsBreadcrumb/SampleDetailsBreadcrumb.svelte';
    import { page } from '$app/state';
    import type { ImageView } from '#lib/api/lightly_studio_local/index.ts';
    import { readImageOptions } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
    import { useQueryClient } from '@tanstack/svelte-query';
    import { createQueryAnnotationsCache } from '#lib/services/maskEditStore/index.ts';
    import SampleDetailsNavigation from './SampleDetailsNavigation/SampleDetailsNavigation.svelte';
    import { ExtensionSlot, type NavigationHrefs } from '#lib/extensions/index.ts';

    const {
        sampleId,
        collection,
        children
    }: {
        sampleId: string;
        collection: Collection;
        children?: Snippet;
    } = $props();

    const collectionId = $derived(collection.collection_id!);

    // Get route parameters from page
    const datasetId = $derived(page.params.dataset_id!);
    const collectionType = $derived(page.params.collection_type!);

    // Setup keyboard shortcuts
    // Handle Escape key
    const handleEscape = () => {
        if (datasetId && collectionType) {
            goto(routeHelpers.toImages(datasetId, collectionType, collectionId));
        }
    };

    useEndEditModeWhenLeavingUneditableSample();

    const { image, refetch } = useImage(() => ({ sampleId }));
    const queryClient = useQueryClient();
    const annotationsCache = $derived(
        createQueryAnnotationsCache(
            queryClient,
            readImageOptions({ path: { sample_id: sampleId } }),
            (imageView) => imageView.annotations
        )
    );

    const toSampleHref = (targetSampleId: string) =>
        routeHelpers.toSample({
            sampleId: targetSampleId,
            datasetId,
            collectionType,
            collectionId
        });

    let sampleURL = $derived(getImageURLById(sampleId));
    const sampleImage = $derived(image.data as ImageView | undefined);
</script>

{#if sampleImage}
    <SampleDetailsPanel
        {collectionId}
        {sampleId}
        {sampleURL}
        sample={{
            ...sampleImage.sample,
            width: sampleImage.width,
            height: sampleImage.height,
            annotations: sampleImage.annotations
        }}
        {annotationsCache}
        {refetch}
        {handleEscape}
    >
        {#if children}
            {@render children()}
            <ExtensionSlot name="sample.details.navigation" props={{ sampleId, toSampleHref }}>
                {#snippet children(hrefs?: NavigationHrefs)}
                    <SampleDetailsNavigation {hrefs} />
                {/snippet}
            </ExtensionSlot>
        {/if}
        {#snippet breadcrumb({ collection: rootCollection })}
            <ExtensionSlot name="sample.details.breadcrumb" props={{ sampleId }}>
                <SampleDetailsBreadcrumb {rootCollection} />
            </ExtensionSlot>
        {/snippet}
        {#snippet notice()}
            <!-- Keyed, so the lock of the previous sample never applies to the next one. -->
            {#key sampleId}
                <ExtensionSlot name="sample.details.notice" props={{ sampleId }} />
            {/key}
        {/snippet}
        {#snippet headerActions()}
            <ExtensionSlot
                name="sample.details.header-actions"
                props={{ sampleId, toSampleHref }}
            />
        {/snippet}
        {#snippet sidePanelHeader()}
            <ExtensionSlot name="sample.details.side-panel" props={{ sampleId }} />
        {/snippet}
        {#snippet metadataValue()}
            <SampleMetadata sample={sampleImage} />
        {/snippet}
    </SampleDetailsPanel>
{/if}
