<script lang="ts">
    import { Button, FormField } from '#lib/components/index.ts';
    import { Input } from '#lib/components/ui/input/index.ts';
    import { Checkbox } from '#lib/components/ui/checkbox/index.ts';
    import { getErrorMessage } from '#lib/api/ApiError.ts';
    import { exportCollectionSceneUpdateWrite } from '#lib/api/lightly_studio_local/index.ts';
    import { withRequestQuery, type RequestQuery } from '../withRequestQuery';

    type WriteBody = Parameters<typeof exportCollectionSceneUpdateWrite>[0]['body'];

    interface Props {
        /** The ID of the collection the export runs on. */
        collectionId: string;
        /** The name of the dataset, shown in the label path. */
        datasetName?: string;
        /** Whether the shared export fields are valid. */
        canExport: boolean;
        /** Builds the request body from the shared export fields. */
        requestBody: () => Omit<WriteBody, 'output_uri'>;
        /** The query that an extension adds to the write request. */
        requestQuery: () => RequestQuery | undefined;
    }

    let {
        collectionId,
        datasetName = '<dataset>',
        canExport,
        requestBody,
        requestQuery
    }: Props = $props();

    // An `s3://` URI with a bucket, e.g. `s3://bucket` or `s3://bucket/prefix`.
    const S3_URI_PATTERN = /^s3:\/\/[^/]+/;

    let bucketUri = $state('');
    let useRecordingPath = $state(true);
    let addDatasetFolder = $state(true);
    let writtenUris = $state<string[]>([]);
    let isWriting = $state(false);
    let writeError = $state('');

    const canWrite = $derived(canExport && (useRecordingPath || S3_URI_PATTERN.test(bucketUri)));

    async function handleWrite() {
        isWriting = true;
        writeError = '';
        writtenUris = [];
        try {
            const response = await exportCollectionSceneUpdateWrite(
                withRequestQuery(
                    {
                        path: { collection_id: collectionId },
                        // Without an output URI, each file goes next to its recording's path.
                        body: {
                            ...requestBody(),
                            output_uri: useRecordingPath ? null : bucketUri,
                            add_dataset_folder: useRecordingPath && addDatasetFolder
                        }
                    },
                    requestQuery()
                )
            );
            if (response.error) throw response.error;
            if (!response.data) throw new Error('Unexpected empty response data');
            writtenUris = response.data.uris;
        } catch (e) {
            writeError = `Export failed: ${getErrorMessage(e, 'Unknown error')}`;
        } finally {
            isWriting = false;
        }
    }
</script>

<div class="space-y-4 pt-2">
    <label class="flex items-center gap-2 text-sm">
        <Checkbox
            bind:checked={useRecordingPath}
            data-testid="scene-update-recording-path-checkbox"
        />
        Use recording path
    </label>
    {#if useRecordingPath}
        <label class="flex items-center gap-2 text-sm">
            <Checkbox
                bind:checked={addDatasetFolder}
                data-testid="scene-update-dataset-folder-checkbox"
            />
            Add dataset name after labels/
        </label>
        <p class="text-sm text-muted-foreground">
            Each file goes to the labels folder of its recording's bucket, on the same path:
            s3://bucket/recordings/run/rec.mcap gives
            {addDatasetFolder
                ? `s3://bucket/labels/${datasetName}/run/rec.mcap`
                : 's3://bucket/labels/run/rec.mcap'}.
        </p>
    {:else}
        <FormField label="S3 Bucket">
            <Input bind:value={bucketUri} placeholder="s3://bucket" />
        </FormField>
    {/if}
    <p class="text-sm text-muted-foreground">
        If a file with the same name is already in the bucket, nothing is written and no file is
        overwritten. If the upload fails part-way, the files it wrote are removed, so you can try
        again.
    </p>
    {#if writeError}
        <p class="text-sm text-destructive">{writeError}</p>
    {/if}
    <Button
        variant="default"
        isPending={isWriting}
        buttonProps={{
            class: 'w-full',
            disabled: !canWrite,
            onclick: handleWrite,
            'data-testid': 'scene-update-write-button'
        }}
    >
        Write to cloud
    </Button>
    {#if writtenUris.length > 0}
        <ul class="space-y-1 text-sm">
            {#each writtenUris as uri (uri)}
                <li class="break-all">{uri}</li>
            {/each}
        </ul>
    {/if}
</div>
