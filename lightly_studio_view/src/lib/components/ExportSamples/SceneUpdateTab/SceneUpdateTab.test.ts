import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import SceneUpdateTab from './SceneUpdateTab.svelte';
import { registry } from '#lib/extensions/registry.ts';
import type { SlotRegistry } from '#lib/extensions/index.ts';
import FakeExportOptionsSlotItem from '#lib/extensions/ExtensionSlot/FakeExportOptionsSlotItem.test.svelte';

const mocks = vi.hoisted(() => ({
    exportCollectionSceneUpdatePrepare: vi.fn(),
    exportCollectionSceneUpdateWrite: vi.fn(),
    triggerDownload: vi.fn(),
    createQuery: vi.fn()
}));

vi.mock('#lib/api/lightly_studio_local/index.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/api/lightly_studio_local/index.ts')>()),
    exportCollectionSceneUpdatePrepare: mocks.exportCollectionSceneUpdatePrepare,
    exportCollectionSceneUpdateWrite: mocks.exportCollectionSceneUpdateWrite
}));
vi.mock('#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<
        typeof import('#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts')
    >()),
    exportCollectionSceneUpdateOptionsOptions: (options: unknown) => ({
        queryKey: ['scene-update-options', options]
    })
}));
vi.mock('@tanstack/svelte-query', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@tanstack/svelte-query')>()),
    createQuery: mocks.createQuery
}));
vi.mock('../useExportDownload', async (importOriginal) => {
    const actual = await importOriginal<typeof import('../useExportDownload')>();
    return { ...actual, triggerDownload: mocks.triggerDownload };
});

vi.mock('#lib/extensions/registry.ts', () => ({ registry: {} as SlotRegistry }));
vi.mock('$app/state', () => ({
    page: {
        params: { dataset_id: 'dataset-id' },
        data: {
            collection: { collection_id: 'c1', name: 'cameras' },
            collectionHierarchy: [{ collection_id: 'dataset-id', name: 'fleet' }]
        }
    }
}));

const auth = vi.hoisted(() => ({ role: undefined as string | undefined }));
vi.mock('#lib/hooks/useAuth/useAuth.ts', () => ({
    default: () => ({
        user: auth.role ? { role: auth.role, email: `${auth.role}@example.com` } : undefined,
        isAuthenticated: !!auth.role
    })
}));

const defaultOptions = {
    sequence_count: 1,
    annotation_collections: [
        { collection_id: 'pred-id', name: 'predictions', frame_ids: ['map', 'base_link'] },
        { collection_id: 'gt-id', name: 'ground_truth', frame_ids: ['odom', 'base_link'] }
    ],
    topic: '/perception/detections_3d',
    suffix: '_labeled',
    attribute_count: 0
};
const defaultProps = { collectionId: 'c1', scope: { sequence_id: 's1' } };

describe('SceneUpdateTab', () => {
    beforeEach(() => {
        vi.resetAllMocks();
        mocks.createQuery.mockReturnValue({ data: defaultOptions });
        auth.role = undefined;
        delete registry['export.scene-update.options'];
    });

    it.each([
        ['viewer', false],
        ['labeler', false],
        ['editor', true]
    ])('offers the s3 write to %s: %s', (role, shown) => {
        auth.role = role;
        render(SceneUpdateTab, { props: defaultProps });

        expect(screen.getByTestId('scene-update-download-button')).toBeVisible();
        expect(screen.queryByTestId('scene-update-cloud-tab') !== null).toBe(shown);
    });

    it('defaults to ground_truth, the first frame, and the default topic and suffix', async () => {
        mocks.exportCollectionSceneUpdatePrepare.mockResolvedValue({
            data: { export_key: 'key-1' }
        });
        render(SceneUpdateTab, { props: defaultProps });
        await fireEvent.click(screen.getByTestId('scene-update-download-button'));
        await waitFor(() => {
            expect(mocks.exportCollectionSceneUpdatePrepare).toHaveBeenCalledWith({
                path: { collection_id: 'c1' },
                body: {
                    sequence_id: 's1',
                    annotation_collection_id: 'gt-id',
                    target_frame_id: 'odom',
                    topic: '/perception/detections_3d',
                    suffix: '_labeled'
                }
            });
        });
    });

    it('defaults to the first frame of the selected source', async () => {
        mocks.createQuery.mockReturnValue({
            data: {
                ...defaultOptions,
                annotation_collections: [
                    {
                        collection_id: 'pred-id',
                        name: 'predictions',
                        frame_ids: ['map', 'base_link']
                    }
                ]
            }
        });
        mocks.exportCollectionSceneUpdatePrepare.mockResolvedValue({
            data: { export_key: 'key-1' }
        });
        render(SceneUpdateTab, { props: defaultProps });
        await fireEvent.click(screen.getByTestId('scene-update-download-button'));
        await waitFor(() => {
            expect(mocks.exportCollectionSceneUpdatePrepare).toHaveBeenCalledWith({
                path: { collection_id: 'c1' },
                body: expect.objectContaining({
                    annotation_collection_id: 'pred-id',
                    target_frame_id: 'map'
                })
            });
        });
    });

    it('download sends the edited topic and suffix', async () => {
        mocks.exportCollectionSceneUpdatePrepare.mockResolvedValue({
            data: { export_key: 'key-1' }
        });
        render(SceneUpdateTab, { props: defaultProps });
        await fireEvent.input(screen.getByTestId('scene-update-topic-input'), {
            target: { value: '/custom/cuboids' }
        });
        await fireEvent.input(screen.getByTestId('scene-update-suffix-input'), {
            target: { value: '_custom' }
        });
        await fireEvent.click(screen.getByTestId('scene-update-download-button'));
        await waitFor(() => {
            expect(mocks.exportCollectionSceneUpdatePrepare).toHaveBeenCalledWith({
                path: { collection_id: 'c1' },
                body: expect.objectContaining({ topic: '/custom/cuboids', suffix: '_custom' })
            });
        });
    });

    it('invalid suffix or empty topic disables the download', async () => {
        render(SceneUpdateTab, { props: defaultProps });
        const button = screen.getByTestId('scene-update-download-button');
        await fireEvent.input(screen.getByTestId('scene-update-suffix-input'), {
            target: { value: '_x/y' }
        });
        expect(button).toBeDisabled();
        await fireEvent.input(screen.getByTestId('scene-update-suffix-input'), {
            target: { value: '_x' }
        });
        await fireEvent.input(screen.getByTestId('scene-update-topic-input'), {
            target: { value: '' }
        });
        expect(button).toBeDisabled();
    });

    it('download sends the sequence scope and triggers the download URL', async () => {
        mocks.exportCollectionSceneUpdatePrepare.mockResolvedValue({
            data: { export_key: 'key-1' }
        });
        const reportResult = vi.fn();
        render(SceneUpdateTab, {
            props: { ...defaultProps, onDownloadClick: () => reportResult }
        });
        await fireEvent.click(screen.getByTestId('scene-update-download-button'));
        await waitFor(() => {
            expect(mocks.triggerDownload).toHaveBeenCalledWith(
                expect.stringMatching(/\/export\/download\/key-1$/)
            );
            expect(reportResult).toHaveBeenCalledWith(true);
        });
    });

    it('shows an error message and reports the failure when the download fails', async () => {
        mocks.exportCollectionSceneUpdatePrepare.mockRejectedValue(new Error('Network error'));
        const reportResult = vi.fn();
        render(SceneUpdateTab, {
            props: { ...defaultProps, onDownloadClick: () => reportResult }
        });
        await fireEvent.click(screen.getByTestId('scene-update-download-button'));
        await waitFor(() => {
            expect(screen.getByText(/Export failed/)).toBeInTheDocument();
            expect(reportResult).toHaveBeenCalledWith(false);
        });
    });

    it('shows the download by default and the s3 write in the cloud tab', async () => {
        render(SceneUpdateTab, { props: defaultProps });
        expect(screen.getByTestId('scene-update-download-button')).toBeVisible();
        expect(screen.getByTestId('scene-update-write-button')).not.toBeVisible();
        await fireEvent.click(screen.getByTestId('scene-update-cloud-tab'));
        expect(screen.getByTestId('scene-update-download-button')).not.toBeVisible();
        expect(screen.getByTestId('scene-update-write-button')).toBeVisible();
    });

    it('shows the dataset name of the page in the label path', async () => {
        render(SceneUpdateTab, { props: defaultProps });
        await fireEvent.click(screen.getByTestId('scene-update-cloud-tab'));
        expect(screen.getByText(/s3:\/\/bucket\/labels\/fleet\/run\/rec\.mcap/)).toBeVisible();
    });

    it('write sends the shared export fields to the recording path', async () => {
        mocks.exportCollectionSceneUpdateWrite.mockResolvedValue({
            data: { uris: ['s3://b/labels/run/x_labeled.mcap'] }
        });
        render(SceneUpdateTab, { props: defaultProps });
        await fireEvent.click(screen.getByTestId('scene-update-cloud-tab'));
        await fireEvent.click(screen.getByTestId('scene-update-write-button'));
        await waitFor(() => {
            expect(mocks.exportCollectionSceneUpdateWrite).toHaveBeenCalledWith({
                path: { collection_id: 'c1' },
                body: {
                    sequence_id: 's1',
                    annotation_collection_id: 'gt-id',
                    target_frame_id: 'odom',
                    topic: '/perception/detections_3d',
                    suffix: '_labeled',
                    output_uri: null,
                    add_dataset_folder: true
                }
            });
        });
    });

    it('no shared frame disables both actions', async () => {
        mocks.createQuery.mockReturnValue({
            data: {
                ...defaultOptions,
                annotation_collections: [
                    { collection_id: 'gt-id', name: 'ground_truth', frame_ids: [] }
                ]
            }
        });
        render(SceneUpdateTab, { props: defaultProps });
        await fireEvent.click(screen.getByTestId('scene-update-cloud-tab'));
        expect(
            screen.getByText('The selected recordings share no coordinate frame.')
        ).toBeInTheDocument();
        expect(screen.getByTestId('scene-update-download-button')).toBeDisabled();
        expect(screen.getByTestId('scene-update-write-button')).toBeDisabled();
    });

    it('no matching sequences shows the filter message', () => {
        mocks.createQuery.mockReturnValue({
            data: {
                ...defaultOptions,
                sequence_count: 0,
                annotation_collections: [
                    { collection_id: 'gt-id', name: 'ground_truth', frame_ids: [] }
                ]
            }
        });
        render(SceneUpdateTab, { props: defaultProps });
        expect(screen.getByText('No sequences match the current filters.')).toBeInTheDocument();
        expect(
            screen.queryByText('The selected recordings share no coordinate frame.')
        ).not.toBeInTheDocument();
        expect(screen.getByTestId('scene-update-download-button')).toBeDisabled();
    });

    describe('export options slot', () => {
        beforeEach(() => {
            registry['export.scene-update.options'] = [FakeExportOptionsSlotItem];
        });

        it('merges options and clears only the contribution of the selected component', async () => {
            registry['export.scene-update.options'] = [
                FakeExportOptionsSlotItem,
                FakeExportOptionsSlotItem
            ];
            mocks.exportCollectionSceneUpdatePrepare.mockResolvedValue({
                data: { export_key: 'key-1' }
            });
            render(SceneUpdateTab, { props: defaultProps });
            const download = screen.getByTestId('scene-update-download-button');
            await fireEvent.click(screen.getAllByText('Include metadata')[1]);
            await fireEvent.click(download);
            await waitFor(() => {
                expect(mocks.exportCollectionSceneUpdatePrepare).toHaveBeenLastCalledWith(
                    expect.objectContaining({ query: { extra: 'x', metadata: 'yes' } })
                );
            });

            await fireEvent.click(screen.getAllByText('Clear options')[0]);
            await fireEvent.click(download);
            await waitFor(() => {
                expect(mocks.exportCollectionSceneUpdatePrepare).toHaveBeenLastCalledWith(
                    expect.objectContaining({ query: { metadata: 'yes' } })
                );
            });
        });

        it('renders the export options slot below the fields', () => {
            render(SceneUpdateTab, { props: defaultProps });
            expect(screen.getByTestId('fake-export-options')).toHaveTextContent('c1');
        });

        it("sends the slot's query with the prepare call", async () => {
            mocks.exportCollectionSceneUpdatePrepare.mockResolvedValue({
                data: { export_key: 'key-1' }
            });
            render(SceneUpdateTab, { props: defaultProps });
            await fireEvent.click(screen.getByTestId('scene-update-download-button'));
            await waitFor(() => {
                expect(mocks.exportCollectionSceneUpdatePrepare).toHaveBeenCalledWith(
                    expect.objectContaining({ query: { extra: 'x' } })
                );
            });
        });

        it("sends the slot's query with the write call", async () => {
            auth.role = 'editor';
            mocks.exportCollectionSceneUpdateWrite.mockResolvedValue({ data: { uris: [] } });
            render(SceneUpdateTab, { props: defaultProps });
            await fireEvent.click(screen.getByTestId('scene-update-cloud-tab'));
            await fireEvent.click(screen.getByTestId('scene-update-write-button'));
            await waitFor(() => {
                expect(mocks.exportCollectionSceneUpdateWrite).toHaveBeenCalledWith(
                    expect.objectContaining({ query: { extra: 'x' } })
                );
            });
        });
    });

    it('sends no query without a slot component', async () => {
        mocks.exportCollectionSceneUpdatePrepare.mockResolvedValue({
            data: { export_key: 'key-1' }
        });
        render(SceneUpdateTab, { props: defaultProps });
        await fireEvent.click(screen.getByTestId('scene-update-download-button'));
        await waitFor(() => {
            expect(mocks.exportCollectionSceneUpdatePrepare).toHaveBeenCalled();
        });
        expect(mocks.exportCollectionSceneUpdatePrepare.mock.calls[0][0]).not.toHaveProperty(
            'query'
        );
    });
});
