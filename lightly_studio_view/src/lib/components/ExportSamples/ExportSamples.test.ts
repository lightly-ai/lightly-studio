import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { writable } from 'svelte/store';
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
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
    exportCollectionAnnotationsPrepare: vi.fn(),
    exportCollectionCaptionsPrepare: vi.fn(),
    exportCollectionYoutubeVisPrepare: vi.fn(),
    exportCollectionSceneUpdatePrepare: vi.fn(),
    closeExportDialog: vi.fn(),
    triggerDownload: vi.fn(),
    trackExportTriggered: vi.fn(),
    handleAnnotationDownloadClick: vi.fn()
}));

vi.mock('#lib/api/lightly_studio_local/index.ts', async (importOriginal) => {
    const actual = await importOriginal<typeof import('#lib/api/lightly_studio_local/index.ts')>();
    return {
        ...actual,
        exportCollectionPrepare: mocks.exportCollectionPrepare,
        exportCollectionAnnotationsPrepare: mocks.exportCollectionAnnotationsPrepare,
        exportCollectionCaptionsPrepare: mocks.exportCollectionCaptionsPrepare,
        exportCollectionYoutubeVisPrepare: mocks.exportCollectionYoutubeVisPrepare,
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
const IMAGE_FILTER = { filter_type: 'image', width: { min: 640 } };
const VIDEO_FILTER = { filter_type: 'video', width: { min: 1280 } };

vi.mock('#lib/hooks/index.ts', () => ({
    useExportDialog: () => ({
        isExportDialogOpen: isExportDialogOpenStore,
        openExportDialog: vi.fn(),
        closeExportDialog: mocks.closeExportDialog
    }),
    useGlobalStorage: () => ({
        filteredSampleCount: filteredSampleCountStore
    }),
    useAuth: () => ({ user: undefined }),
    hasMinimumRole: () => true,
    useAnnotationCollections: () => ({
        data: [{ collection_id: 'source-1', name: 'ground_truth' }]
    }),
    useImageFilters: () => ({ imageFilter: writable(IMAGE_FILTER) }),
    useVideoFilters: () => ({ videoFilter: writable(VIDEO_FILTER) }),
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

const selectExportType = async (user: ReturnType<typeof userEvent.setup>, label: string) => {
    await user.click(screen.getByTestId('export-type-select'));
    await user.click(await screen.findByRole('option', { name: label }));
};

describe('ExportSamples', () => {
    beforeAll(() => {
        // bits-ui Select uses pointer-capture APIs that jsdom does not implement.
        Element.prototype.hasPointerCapture = vi.fn(() => false);
        Element.prototype.setPointerCapture = vi.fn();
        Element.prototype.releasePointerCapture = vi.fn();
    });

    beforeEach(() => {
        Object.values(mocks).forEach((mock) => mock.mockReset());
        pageMock.route.id = null;
        pageMock.params = { collection_id: 'test-collection' };
        pageMock.data.collection.sample_type = 'image';
        isExportDialogOpenStore.set(true);
        filteredSampleCountStore.set(100);
    });

    it.each([
        {
            sampleType: 'image',
            label: 'Image Filenames',
            testId: 'submit-button-samples',
            prepare: mocks.exportCollectionPrepare,
            body: { collection_filter: IMAGE_FILTER }
        },
        ...[
            ['Image Classifications (CSV)', 'classifications', 'classification_csv'],
            ['Image Object Detections (COCO)', 'annotations-coco', 'object_detection_coco'],
            ['Image Object Detections (YOLO)', 'annotations-yolo', 'object_detection_yolo'],
            ['Image Segmentation (COCO)', 'instance-segmentations', 'segmentation_mask_coco'],
            [
                'Image Segmentation Polygons (YOLO)',
                'instance-segmentations-yolo',
                'instance_segmentation_yolo'
            ],
            ['Image Segmentation Mask (PASCAL VOC)', 'semantic-segmentations', 'pascal_voc']
        ].map(([label, testIdSuffix, exportFormat]) => ({
            sampleType: 'image',
            label,
            testId: `submit-button-${testIdSuffix}`,
            prepare: mocks.exportCollectionAnnotationsPrepare,
            body: {
                export_format: exportFormat,
                annotation_collection_id: 'source-1',
                image_filter: IMAGE_FILTER
            }
        })),
        {
            sampleType: 'image',
            label: 'Image Captions',
            testId: 'submit-button-captions',
            prepare: mocks.exportCollectionCaptionsPrepare,
            body: { image_filter: IMAGE_FILTER }
        },
        {
            sampleType: 'video',
            label: 'Video Classifications (CSV)',
            testId: 'submit-button-classifications',
            prepare: mocks.exportCollectionAnnotationsPrepare,
            body: {
                export_format: 'classification_csv',
                annotation_collection_id: 'source-1',
                video_filter: VIDEO_FILTER
            }
        },
        {
            sampleType: 'video',
            label: 'YouTube-VIS Video Segmentation Masks',
            testId: 'submit-button-youtube-vis-instance-segmentations',
            prepare: mocks.exportCollectionYoutubeVisPrepare,
            body: { video_filter: VIDEO_FILTER }
        }
    ])(
        'downloads "$label" with the format and the filter of the $sampleType collection',
        async ({ sampleType, label, testId, prepare, body }) => {
            const user = userEvent.setup();
            pageMock.data.collection.sample_type = sampleType;
            prepare.mockResolvedValue({ data: { export_key: 'key123' } });
            render(ExportSamples);

            await selectExportType(user, label);
            await user.click(await screen.findByTestId(testId));

            await waitFor(() =>
                expect(mocks.triggerDownload).toHaveBeenCalledWith(
                    expect.stringContaining('/export/download/key123')
                )
            );
            expect(prepare).toHaveBeenCalledExactlyOnceWith({
                path: { collection_id: 'test-collection' },
                body
            });
        }
    );

    it('shows the error of a failed export and allows a retry', async () => {
        const user = userEvent.setup();
        mocks.exportCollectionPrepare
            .mockRejectedValueOnce(new Error('Network error'))
            .mockResolvedValueOnce({ data: { export_key: 'key123' } });
        render(ExportSamples);

        await user.click(screen.getByTestId('submit-button-samples'));
        expect(await screen.findByText('Export failed: Network error')).toBeInTheDocument();
        expect(mocks.triggerDownload).not.toHaveBeenCalled();

        await user.click(screen.getByTestId('submit-button-samples'));
        await waitFor(() => expect(mocks.triggerDownload).toHaveBeenCalledOnce());
        await waitFor(() => expect(screen.queryByText(/Export failed/)).not.toBeInTheDocument());
    });

    it('reports the selected format when the user closes the dialog', async () => {
        const user = userEvent.setup();
        render(ExportSamples);

        await selectExportType(user, 'Image Captions');
        await user.click(screen.getByRole('button', { name: 'Close' }));

        expect(mocks.closeExportDialog).toHaveBeenCalledExactlyOnceWith({
            collectionId: 'test-collection',
            exportFormat: 'captions'
        });
    });

    it.each([
        { count: 1, label: '1 sample' },
        { count: 2, label: '2 samples' }
    ])('shows "$label" for a sample count of $count', ({ count, label }) => {
        filteredSampleCountStore.set(count);
        render(ExportSamples);

        expect(screen.getByText(label)).toBeInTheDocument();
    });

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
