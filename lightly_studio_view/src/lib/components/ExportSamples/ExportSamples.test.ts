import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { writable } from 'svelte/store';
import { describe, expect, it, vi } from 'vitest';
import { APP_ROUTES } from '#lib/routes.ts';
import ExportSamples from './ExportSamples.svelte';

const pageMock = vi.hoisted(() => ({
    params: { collection_id: 'test-collection' } as Record<string, string>,
    route: { id: null as string | null },
    data: { collection: { sample_type: 'image' } }
}));
vi.mock('$app/state', () => ({ page: pageMock }));

const mocks = vi.hoisted(() => ({
    exportCollectionPrepare: vi.fn(),
    exportCollectionSceneUpdatePrepare: vi.fn(),
    triggerDownload: vi.fn(),
    trackExportTriggered: vi.fn(),
    handleAnnotationDownloadClick: vi.fn()
}));

vi.mock('#lib/api/lightly_studio_local/index.ts', async (importOriginal) => {
    const actual = await importOriginal<typeof import('#lib/api/lightly_studio_local/index.ts')>();
    return {
        ...actual,
        exportCollectionPrepare: mocks.exportCollectionPrepare,
        exportCollectionSceneUpdatePrepare: mocks.exportCollectionSceneUpdatePrepare
    };
});

vi.mock('@tanstack/svelte-query', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@tanstack/svelte-query')>()),
    createQuery: () => ({
        data: {
            sequence_count: 1,
            annotation_collections: [
                { collection_id: 'gt-id', name: 'ground_truth', frame_ids: ['map'] }
            ],
            topic: '/detections',
            suffix: '_labeled',
            attribute_count: 2
        }
    })
}));

vi.mock('./useExportDownload', async (importOriginal) => {
    const actual = await importOriginal<typeof import('./useExportDownload')>();
    return {
        ...actual,
        triggerDownload: mocks.triggerDownload
    };
});

const isExportDialogOpenStore = writable(true);
const filteredSampleCountStore = writable(100);

vi.mock('#lib/hooks/index.ts', () => ({
    useExportDialog: () => ({
        isExportDialogOpen: isExportDialogOpenStore,
        openExportDialog: vi.fn(),
        closeExportDialog: vi.fn()
    }),
    useGlobalStorage: () => ({
        filteredSampleCount: filteredSampleCountStore
    }),
    useAuth: () => ({ user: undefined }),
    hasMinimumRole: () => true,
    useAnnotationCollections: () => ({ data: [] }),
    useImageFilters: () => ({ imageFilter: writable(null) }),
    useVideoFilters: () => ({ videoFilter: writable(null) }),
    useMcapSequenceFilters: () => ({ mcapSequenceFilter: writable(null) })
}));

vi.mock('./useExportTracking/useExportTracking', () => ({
    useExportTracking: () => ({
        handleAnnotationDownloadClick: mocks.handleAnnotationDownloadClick,
        trackExportTriggered: mocks.trackExportTriggered,
        trackDialogDefaultFormatSet: vi.fn(),
        trackFormatSelectOpened: vi.fn(),
        trackFormatSelected: vi.fn()
    })
}));

describe('ExportSamples', () => {
    it('reports each export with its own sample count when the dialog is reopened mid-export', async () => {
        let resolveFirst!: (value: { data: { export_key: string } }) => void;
        let rejectSecond!: (error: Error) => void;
        mocks.exportCollectionPrepare
            .mockReturnValueOnce(new Promise((resolve) => (resolveFirst = resolve)))
            .mockReturnValueOnce(new Promise((_, reject) => (rejectSecond = reject)));

        render(ExportSamples);
        expect(screen.getByTestId('export-type-select')).not.toBeDisabled();
        await fireEvent.click(screen.getByTestId('submit-button-samples'));
        await waitFor(() => expect(screen.getByTestId('export-type-select')).toBeDisabled());

        isExportDialogOpenStore.set(false);
        await waitFor(() =>
            expect(screen.queryByTestId('submit-button-samples')).not.toBeInTheDocument()
        );
        filteredSampleCountStore.set(5);
        isExportDialogOpenStore.set(true);
        await fireEvent.click(await screen.findByTestId('submit-button-samples'));

        resolveFirst({ data: { export_key: 'key123' } });
        await waitFor(() =>
            expect(mocks.trackExportTriggered).toHaveBeenLastCalledWith(
                expect.objectContaining({ exportType: 'samples', sampleCount: 100, success: true })
            )
        );
        expect(screen.getByTestId('export-type-select')).toBeDisabled();

        rejectSecond(new Error('Network error'));
        await waitFor(() =>
            expect(mocks.trackExportTriggered).toHaveBeenLastCalledWith(
                expect.objectContaining({ exportType: 'samples', sampleCount: 5, success: false })
            )
        );
        expect(mocks.trackExportTriggered).toHaveBeenCalledTimes(2);
        expect(screen.getByTestId('export-type-select')).not.toBeDisabled();
    });

    it('exports only the open sequence on the MCAP file page', async () => {
        pageMock.route.id = APP_ROUTES.pointCloudLabeling;
        pageMock.params.sequence_id = 'sequence-1';
        pageMock.data.collection.sample_type = 'sequence';
        mocks.exportCollectionSceneUpdatePrepare.mockResolvedValue({
            data: { export_key: 'key123' }
        });
        isExportDialogOpenStore.set(true);
        render(ExportSamples);

        expect(screen.getByText('Export the currently open sequence.')).toBeInTheDocument();
        await fireEvent.click(await screen.findByTestId('scene-update-download-button'));
        await waitFor(() =>
            expect(mocks.exportCollectionSceneUpdatePrepare).toHaveBeenCalledWith(
                expect.objectContaining({
                    body: expect.objectContaining({ sequence_id: 'sequence-1' })
                })
            )
        );
        expect(mocks.handleAnnotationDownloadClick).toHaveBeenLastCalledWith(
            'scene_update_mcap',
            2
        );
    });
});
