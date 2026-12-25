<script lang="ts">
    import { page } from '$app/state';
    import { exportCollectionPrepare } from '#lib/api/lightly_studio_local/index.ts';
    import { useImageFilters } from '#lib/hooks/index.ts';
    import { useExportDownload, triggerDownload } from '../useExportDownload';
    import ExportDownloadButton from '../ExportDownloadButton/ExportDownloadButton.svelte';
    import { PUBLIC_LIGHTLY_STUDIO_API_URL } from '$app/env/public';

    interface Props {
        /** Optional callback invoked when the download button is clicked. Returns the callback that reports the result. */
        onDownloadClick?: () => (success: boolean) => void;
    }

    let { onDownloadClick }: Props = $props();

    const collectionId = page.params.collection_id!;
    const { imageFilter } = useImageFilters();

    const {
        isLoading: exportIsLoading,
        errorMessage,
        handleDownload: handleExport
    } = useExportDownload(async () => {
        const response = await exportCollectionPrepare({
            path: { collection_id: collectionId },
            body: {
                collection_filter: $imageFilter
            }
        });
        if (response.error) throw response.error;
        const exportKey = response.data?.export_key;
        if (!exportKey) throw new Error('Unexpected empty response data');
        triggerDownload(
            `${PUBLIC_LIGHTLY_STUDIO_API_URL}api/collections/${collectionId}/export/download/${exportKey}`
        );
    });
</script>

<div class="pt-2">
    <ExportDownloadButton
        isLoading={$exportIsLoading}
        errorMessage={$errorMessage}
        onclick={async () => {
            const reportResult = onDownloadClick?.();
            const success = await handleExport();
            reportResult?.(success);
        }}
        testId="submit-button-samples"
    />
</div>
