<script lang="ts">
    import { createQuery } from '@tanstack/svelte-query';
    import { FormField, Select, AnnotationSourceSelect } from '#lib/components/index.ts';
    import * as Tabs from '#lib/components/ui/tabs/index.js';
    import { exportCollectionSceneUpdatePrepare } from '#lib/api/lightly_studio_local/index.ts';
    import { exportCollectionSceneUpdateOptionsOptions } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
    import { PUBLIC_LIGHTLY_STUDIO_API_URL } from '$app/env/public';
    import { useExportDownload, triggerDownload } from '../useExportDownload';
    import ExportDownloadButton from '../ExportDownloadButton/ExportDownloadButton.svelte';
    import SceneUpdateFileFields from './SceneUpdateFileFields/SceneUpdateFileFields.svelte';
    import SceneUpdateS3Write from './SceneUpdateS3Write/SceneUpdateS3Write.svelte';
    import { isValidSuffix } from './sceneUpdateFileOptions';
    import { hasMinimumRole, useAuth } from '#lib/hooks/index.ts';
    import { page } from '$app/state';
    import { getDatasetName } from '../datasetName';
    import type { SceneUpdateScope } from '#lib/extensions/index.ts';
    import { registry } from '#lib/extensions/registry.ts';
    import { withRequestQuery, type RequestQuery } from './withRequestQuery';

    interface Props {
        /** The ID of the collection the export runs on. */
        collectionId: string;
        /** The recordings to export: one sequence or an MCAP sequence filter. */
        scope: SceneUpdateScope;
        /**
         * Optional callback invoked with the number of attributes in the dataset when the download
         * button is clicked. Returns the callback that reports the result.
         */
        onDownloadClick?: (attributeCount?: number) => (success: boolean) => void;
    }

    let { collectionId, scope, onDownloadClick }: Props = $props();

    const datasetName = $derived(
        getDatasetName(
            [page.data.collection, ...(page.data.collectionHierarchy ?? [])],
            page.params.dataset_id
        )
    );

    const { user } = useAuth();
    // Writing to S3 is editor-only in enterprise. The download is open to every role.
    const canWriteToCloud = $derived(hasMinimumRole(user?.role, 'editor'));

    const optionsQuery = createQuery(() =>
        exportCollectionSceneUpdateOptionsOptions({
            path: { collection_id: collectionId },
            body: scope
        })
    );

    let selectedSourceId = $state<string>();
    let selectedFrameId = $state<string>();
    let topicInput = $state<string>();
    let suffixInput = $state<string>();
    const optionQueries: (RequestQuery | undefined)[] = [];
    function requestQuery(): RequestQuery | undefined {
        const query = Object.assign({}, ...optionQueries);
        return Object.keys(query).length ? query : undefined;
    }

    const annotationCollections = $derived(optionsQuery.data?.annotation_collections ?? []);
    const sources = $derived(
        annotationCollections.map((c) => ({
            id: c.collection_id,
            name: c.name
        }))
    );
    const sourceId = $derived(
        selectedSourceId && sources.some((s) => s.id === selectedSourceId)
            ? selectedSourceId
            : (sources.find((s) => s.name === 'ground_truth') ?? sources[0])?.id
    );
    // Each source lists the frames its cuboids can be exported in.
    const frameIds = $derived(
        annotationCollections.find((c) => c.collection_id === sourceId)?.frame_ids ?? []
    );
    const frameId = $derived(
        selectedFrameId && frameIds.includes(selectedFrameId) ? selectedFrameId : frameIds[0]
    );
    // The options give the defaults until the user edits a field.
    const topic = $derived(topicInput ?? optionsQuery.data?.topic ?? '');
    const suffix = $derived(suffixInput ?? optionsQuery.data?.suffix ?? '');
    const hasNoSequences = $derived(optionsQuery.data?.sequence_count === 0);
    const hasNoSharedFrame = $derived(!!sourceId && frameIds.length === 0);
    const canExport = $derived(!!sourceId && !!frameId && !!topic && isValidSuffix(suffix));

    const requestBody = () => ({
        ...scope,
        annotation_collection_id: sourceId!,
        target_frame_id: frameId!,
        topic,
        suffix
    });

    const { isLoading, errorMessage, handleDownload } = useExportDownload(async () => {
        const response = await exportCollectionSceneUpdatePrepare(
            withRequestQuery(
                { path: { collection_id: collectionId }, body: requestBody() },
                requestQuery()
            )
        );
        if (response.error) throw response.error;
        const exportKey = response.data?.export_key;
        if (!exportKey) throw new Error('Unexpected empty response data');
        triggerDownload(
            `${PUBLIC_LIGHTLY_STUDIO_API_URL}api/collections/${collectionId}/export/download/${exportKey}`
        );
    });
</script>

<div class="pt-2">
    <p class="text-sm text-muted-foreground">
        Export the cuboid annotations as Foxglove SceneUpdate MCAP files, one per recording.
    </p>

    <div class="mt-6 space-y-4">
        <FormField label="Annotation Source">
            <AnnotationSourceSelect
                sourceOptions={sources}
                selectedSource={sourceId}
                onSelect={(id) => (selectedSourceId = id)}
            />
        </FormField>
        <FormField label="Coordinate Frame">
            <Select
                items={frameIds.map((id) => ({ value: id, label: id }))}
                value={frameId}
                class="w-full"
                disabled={hasNoSharedFrame}
                onValueChange={(id) => (selectedFrameId = id)}
            />
        </FormField>
        {#if optionsQuery.data}
            <SceneUpdateFileFields
                {topic}
                {suffix}
                onTopicChange={(value) => (topicInput = value)}
                onSuffixChange={(value) => (suffixInput = value)}
            />
        {/if}
        {#if hasNoSequences}
            <p class="text-sm text-destructive">No sequences match the current filters.</p>
        {:else if hasNoSharedFrame}
            <p class="text-sm text-destructive">
                The selected recordings share no coordinate frame.
            </p>
        {/if}
        {#each registry['export.scene-update.options'] ?? [] as Option, index (index)}
            <Option
                {collectionId}
                {scope}
                setRequestQuery={(query) => (optionQueries[index] = query)}
            />
        {/each}
    </div>

    {#snippet downloadButton()}
        <ExportDownloadButton
            isLoading={$isLoading}
            disabled={!canExport}
            errorMessage={$errorMessage}
            onclick={async () => {
                const reportResult = onDownloadClick?.(optionsQuery.data?.attribute_count);
                const success = await handleDownload();
                reportResult?.(success);
            }}
            testId="scene-update-download-button"
        />
    {/snippet}

    {#if canWriteToCloud}
        <Tabs.Root value="local" class="mt-6">
            <FormField label="Destination">
                <Tabs.List class="grid w-full grid-cols-2">
                    <Tabs.Trigger value="local">Local</Tabs.Trigger>
                    <Tabs.Trigger value="cloud" data-testid="scene-update-cloud-tab">
                        Cloud (S3)
                    </Tabs.Trigger>
                </Tabs.List>
            </FormField>
            <Tabs.Content value="local">
                {@render downloadButton()}
            </Tabs.Content>
            <Tabs.Content value="cloud">
                <SceneUpdateS3Write
                    {collectionId}
                    {datasetName}
                    {canExport}
                    {requestBody}
                    {requestQuery}
                />
            </Tabs.Content>
        </Tabs.Root>
    {:else}
        <div class="mt-6">
            {@render downloadButton()}
        </div>
    {/if}
</div>
