import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import SceneUpdateS3Write from './SceneUpdateS3Write.svelte';

const mocks = vi.hoisted(() => ({
    exportCollectionSceneUpdateWrite: vi.fn()
}));

vi.mock('#lib/api/lightly_studio_local/index.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/api/lightly_studio_local/index.ts')>()),
    exportCollectionSceneUpdateWrite: mocks.exportCollectionSceneUpdateWrite
}));

const requestBody = {
    sequence_id: 's1',
    annotation_collection_id: 'gt-id',
    target_frame_id: 'odom',
    topic: '/perception/detections_3d',
    suffix: '_labeled'
};
const defaultProps = {
    collectionId: 'c1',
    canExport: true,
    requestBody: () => requestBody,
    requestQuery: () => undefined
};

async function enterBucket(bucketUri: string) {
    await fireEvent.click(screen.getByTestId('scene-update-recording-path-checkbox'));
    await fireEvent.input(screen.getByPlaceholderText('s3://bucket'), {
        target: { value: bucketUri }
    });
}

describe('SceneUpdateS3Write', () => {
    beforeEach(() => {
        vi.resetAllMocks();
    });

    it('write is disabled until an s3 bucket is entered', async () => {
        render(SceneUpdateS3Write, { props: defaultProps });
        const button = screen.getByTestId('scene-update-write-button');
        await enterBucket('s3://');
        expect(button).toBeDisabled();
        await fireEvent.input(screen.getByPlaceholderText('s3://bucket'), {
            target: { value: 's3://b/p' }
        });
        expect(button).toBeEnabled();
    });

    it('write is disabled when the export fields are invalid', async () => {
        render(SceneUpdateS3Write, { props: { ...defaultProps, canExport: false } });
        expect(screen.getByTestId('scene-update-write-button')).toBeDisabled();
        await enterBucket('s3://b/p');
        expect(screen.getByTestId('scene-update-write-button')).toBeDisabled();
    });

    it('write sends the bucket and shows the written uris', async () => {
        mocks.exportCollectionSceneUpdateWrite.mockResolvedValue({
            data: { uris: ['s3://b/p/x_labeled.mcap'] }
        });
        render(SceneUpdateS3Write, { props: defaultProps });
        await enterBucket('s3://b/p');
        await fireEvent.click(screen.getByTestId('scene-update-write-button'));
        await waitFor(() => {
            expect(screen.getByText('s3://b/p/x_labeled.mcap')).toBeInTheDocument();
        });
        expect(mocks.exportCollectionSceneUpdateWrite).toHaveBeenCalledWith({
            path: { collection_id: 'c1' },
            body: { ...requestBody, output_uri: 's3://b/p', add_dataset_folder: false }
        });
    });

    it('write uses the recording path with the dataset folder by default', async () => {
        mocks.exportCollectionSceneUpdateWrite.mockResolvedValue({
            data: { uris: ['s3://b/labels/ds/run/x.mcap'] }
        });
        render(SceneUpdateS3Write, { props: defaultProps });
        expect(screen.queryByPlaceholderText('s3://bucket')).not.toBeInTheDocument();
        await fireEvent.click(screen.getByTestId('scene-update-write-button'));
        await waitFor(() => {
            expect(screen.getByText('s3://b/labels/ds/run/x.mcap')).toBeInTheDocument();
        });
        expect(mocks.exportCollectionSceneUpdateWrite).toHaveBeenCalledWith({
            path: { collection_id: 'c1' },
            body: { ...requestBody, output_uri: null, add_dataset_folder: true }
        });
    });

    it('shows the dataset name in the label path', () => {
        render(SceneUpdateS3Write, { props: { ...defaultProps, datasetName: 'my_dataset' } });
        expect(
            screen.getByText(/s3:\/\/bucket\/labels\/my_dataset\/run\/rec\.mcap/)
        ).toBeInTheDocument();
    });

    it('write leaves out the dataset folder when it is unchecked', async () => {
        mocks.exportCollectionSceneUpdateWrite.mockResolvedValue({
            data: { uris: ['s3://b/labels/run/x.mcap'] }
        });
        render(SceneUpdateS3Write, { props: defaultProps });
        await fireEvent.click(screen.getByTestId('scene-update-dataset-folder-checkbox'));
        await fireEvent.click(screen.getByTestId('scene-update-write-button'));
        await waitFor(() => {
            expect(mocks.exportCollectionSceneUpdateWrite).toHaveBeenCalledWith({
                path: { collection_id: 'c1' },
                body: { ...requestBody, output_uri: null, add_dataset_folder: false }
            });
        });
    });

    it('write shows the error when the request fails', async () => {
        mocks.exportCollectionSceneUpdateWrite.mockResolvedValue({ error: 'exists' });
        render(SceneUpdateS3Write, { props: defaultProps });
        await enterBucket('s3://b/p');
        await fireEvent.click(screen.getByTestId('scene-update-write-button'));
        await waitFor(() => {
            expect(screen.getByText(/Export failed/)).toBeInTheDocument();
        });
    });
});
