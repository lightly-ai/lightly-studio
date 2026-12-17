import { beforeEach, describe, expect, it, vi } from 'vitest';
import { writable } from 'svelte/store';
import { toast } from 'svelte-sonner';
import { AnnotationClassNotAvailableError } from '$lib/hooks/useCreateLabel/useCreateLabel';
import type { CuboidBox } from '$lib/components/PointCloudLabelingWorkspace/CuboidDraft';
import { useCreateCuboidAnnotation } from './useCreateCuboidAnnotation.svelte';
type Params = Parameters<typeof useCreateCuboidAnnotation>[0];

const {
    createAnnotation,
    createLabel,
    handleCancel,
    handleConfirm,
    requestLabel,
    updateLastAnnotationLabel,
    useAnnotationLabels,
    useCreateAnnotation,
    useCreateLabel,
    useGlobalStorage,
    startWork
} = vi.hoisted(() => ({
    startWork: vi.fn(),
    createAnnotation: vi.fn(),
    createLabel: vi.fn(),
    handleCancel: vi.fn(),
    handleConfirm: vi.fn(),
    requestLabel: vi.fn(),
    updateLastAnnotationLabel: vi.fn(),
    useAnnotationLabels: vi.fn(),
    useCreateAnnotation: vi.fn(),
    useCreateLabel: vi.fn(),
    useGlobalStorage: vi.fn()
}));

vi.mock('$lib/hooks', async () => {
    const { writable } = await import('svelte/store');
    const { AnnotationClassNotAvailableError, getCreateLabelErrorMessage } =
        await import('$lib/hooks/useCreateLabel/useCreateLabel');
    return {
        AnnotationClassNotAvailableError,
        getCreateLabelErrorMessage,
        useAnnotationLabels,
        useCreateAnnotation,
        useCreateLabel,
        useGlobalStorage,
        useSelectClassDialog: () => ({
            open: writable(false),
            requestLabel,
            handleConfirm,
            handleCancel
        }),
        useTracks: () => ({ data: [], refetch: vi.fn().mockResolvedValue({ data: [] }) })
    };
});

vi.mock('$lib/contexts/WorkflowFile.svelte', () => ({
    useWorkflowFileContext: () => ({ startWork })
}));

vi.mock('svelte-sonner', () => ({
    toast: { error: vi.fn(), success: vi.fn() }
}));

describe('useCreateCuboidAnnotation', () => {
    const lastAnnotationLabel = writable<Record<string, string>>({});
    const isEditingMode = writable(true);
    const labels = {
        data: [] as { annotation_label_name: string; annotation_label_id: string }[],
        refetch: vi.fn()
    };
    const box = { center: [0, 0, 0.5], size: [1, 1, 1], yaw: 0 } satisfies CuboidBox;
    let target = {
        targetSource: 'labels' as string | null,
        blockedReason: null as string | null,
        needsPick: false
    };
    const params: Params = {
        getTarget: () => target,
        getCollectionId: () => 'collection-1',
        getDatasetId: () => 'dataset-1',
        getTickSampleId: () => 'sample-1',
        getSequenceId: () => 'sequence-1',
        getSceneFrame: () => ({ frameId: 'lidar-front' })
    };

    beforeEach(() => {
        vi.clearAllMocks();
        target = { targetSource: 'labels', blockedReason: null, needsPick: false };
        lastAnnotationLabel.set({});
        isEditingMode.set(true);
        labels.data = [];
        labels.refetch = vi.fn().mockResolvedValue({ data: [] });
        createLabel.mockResolvedValue({ annotation_label_id: 'new-label' });
        createAnnotation.mockResolvedValue({ sample_id: 'annotation-1' });
        requestLabel.mockResolvedValue({ label: 'car' });
        useAnnotationLabels.mockReturnValue(labels);
        useCreateAnnotation.mockReturnValue({ createAnnotation });
        useCreateLabel.mockReturnValue({ createLabel });
        useGlobalStorage.mockReturnValue({
            lastAnnotationLabel,
            updateLastAnnotationLabel,
            isEditingMode
        });
        startWork.mockResolvedValue(undefined);
    });

    it('starts work on the sequence’s batch file once the cuboid is saved', async () => {
        lastAnnotationLabel.set({ 'collection-1': 'car' });
        labels.data = [{ annotation_label_name: 'car', annotation_label_id: 'label-1' }];

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, vi.fn());

        expect(startWork).toHaveBeenCalledWith('sequence-1');
    });

    it('does not start work when the cuboid could not be saved', async () => {
        lastAnnotationLabel.set({ 'collection-1': 'car' });
        labels.data = [{ annotation_label_name: 'car', annotation_label_id: 'label-1' }];
        createAnnotation.mockRejectedValue(new Error('boom'));

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, vi.fn());

        expect(startWork).not.toHaveBeenCalled();
    });

    it('keeps the cuboid when the batch file cannot move', async () => {
        lastAnnotationLabel.set({ 'collection-1': 'car' });
        labels.data = [{ annotation_label_name: 'car', annotation_label_id: 'label-1' }];
        startWork.mockRejectedValue(new Error('conflict'));
        const onCreated = vi.fn();

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, onCreated);

        expect(onCreated).toHaveBeenCalledWith('annotation-1');
        expect(toast.error).not.toHaveBeenCalled();
    });

    it('skips the class dialog when the last annotation label is remembered', async () => {
        lastAnnotationLabel.set({ 'collection-1': 'car' });
        labels.data = [{ annotation_label_name: 'car', annotation_label_id: 'label-1' }];
        const onCreated = vi.fn();

        await useCreateCuboidAnnotation(params).handleCreateCuboid(
            { center: [1, 2, 3], size: [4, 5, 6], yaw: Math.PI / 2 },
            onCreated
        );

        expect(requestLabel).not.toHaveBeenCalled();
        expect(createLabel).not.toHaveBeenCalled();
        expect(createAnnotation).toHaveBeenCalledWith(
            expect.objectContaining({
                parent_sample_id: 'sample-1',
                annotation_type: 'cuboid_3d',
                annotation_label_id: 'label-1',
                annotation_collection_name: 'labels',
                object_track_id: undefined,
                create_new_track: false,
                cuboid_3d: expect.objectContaining({
                    frame_id: 'lidar-front',
                    px: 1,
                    py: 2,
                    pz: 3,
                    qx: 0,
                    qy: 0,
                    qz: expect.closeTo(Math.SQRT1_2),
                    qw: expect.closeTo(Math.SQRT1_2),
                    sx: 4,
                    sy: 5,
                    sz: 6
                })
            }),
            expect.anything()
        );
        expect(onCreated).toHaveBeenCalledWith('annotation-1');
        expect(toast.success).toHaveBeenCalledWith('Cuboid added to labels');
    });

    it('reports the create cuboid tool by default', async () => {
        lastAnnotationLabel.set({ 'collection-1': 'car' });
        labels.data = [{ annotation_label_name: 'car', annotation_label_id: 'label-1' }];

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, vi.fn());

        expect(createAnnotation).toHaveBeenCalledWith(expect.anything(), {
            tool: 'create-cuboid'
        });
    });

    it('reports the given tool', async () => {
        lastAnnotationLabel.set({ 'collection-1': 'car' });
        labels.data = [{ annotation_label_name: 'car', annotation_label_id: 'label-1' }];

        await useCreateCuboidAnnotation(params).handleCreateCuboid(
            box,
            vi.fn(),
            false,
            'spray-cuboid'
        );

        expect(createAnnotation).toHaveBeenCalledWith(expect.anything(), {
            tool: 'spray-cuboid'
        });
    });

    it('stops with the reason while the annotation sources load', async () => {
        lastAnnotationLabel.set({ 'collection-1': 'car' });
        target = {
            targetSource: null,
            blockedReason: 'Loading annotation sources…',
            needsPick: false
        };

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, vi.fn());

        expect(toast.error).toHaveBeenCalledWith('Loading annotation sources…');
        expect(requestLabel).not.toHaveBeenCalled();
        expect(createAnnotation).not.toHaveBeenCalled();
    });

    it('opens the dialog for a source when none is picked among several', async () => {
        lastAnnotationLabel.set({ 'collection-1': 'car' });
        labels.data = [{ annotation_label_name: 'car', annotation_label_id: 'label-car' }];
        target = { targetSource: null, blockedReason: null, needsPick: true };
        requestLabel.mockImplementation(async () => {
            target = { targetSource: 'preds', blockedReason: null, needsPick: false };
            return { label: 'car' };
        });

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, vi.fn());

        expect(toast.error).not.toHaveBeenCalled();
        expect(requestLabel).toHaveBeenCalledOnce();
        expect(createAnnotation).toHaveBeenCalledWith(
            expect.objectContaining({ annotation_collection_name: 'preds' }),
            expect.anything()
        );
    });

    it('creates nothing when the source dialog is cancelled', async () => {
        lastAnnotationLabel.set({ 'collection-1': 'car' });
        target = { targetSource: null, blockedReason: null, needsPick: true };
        requestLabel.mockResolvedValue(null);

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, vi.fn());

        expect(createAnnotation).not.toHaveBeenCalled();
    });

    it('returns the remembered class of the collection', () => {
        lastAnnotationLabel.set({ 'collection-1': 'car' });

        expect(useCreateCuboidAnnotation(params).getRememberedLabel()).toBe('car');
    });

    it('shows class selection when requested even if a class is remembered', async () => {
        lastAnnotationLabel.set({ 'collection-1': 'truck' });
        requestLabel.mockResolvedValue({ label: 'car' });
        labels.data = [{ annotation_label_name: 'car', annotation_label_id: 'label-car' }];
        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, vi.fn(), true);
        expect(requestLabel).toHaveBeenCalledOnce();
        expect(createAnnotation).toHaveBeenCalledWith(
            expect.objectContaining({ annotation_label_id: 'label-car' }),
            expect.anything()
        );
    });

    it('does not save a remembered class when the requested dialog is cancelled', async () => {
        lastAnnotationLabel.set({ 'collection-1': 'truck' });
        requestLabel.mockResolvedValue(null);
        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, vi.fn(), true);
        expect(requestLabel).toHaveBeenCalledOnce();
        expect(createAnnotation).not.toHaveBeenCalled();
    });

    it('asks for a class, creates it, and remembers the selection', async () => {
        const onCreated = vi.fn();

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, onCreated);

        expect(requestLabel).toHaveBeenCalledOnce();
        expect(createLabel).toHaveBeenCalledWith({
            dataset_id: 'dataset-1',
            annotation_label_name: 'car'
        });
        expect(updateLastAnnotationLabel).toHaveBeenCalledWith('collection-1', 'car');
        expect(createAnnotation).toHaveBeenCalledWith(
            expect.objectContaining({ annotation_label_id: 'new-label' }),
            expect.anything()
        );
        expect(onCreated).toHaveBeenCalledWith('annotation-1');
    });

    it('creates a new track with the cuboid when selected', async () => {
        requestLabel.mockResolvedValue({
            label: 'car',
            track: { objectTrackId: null, isNewTrack: true }
        });

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, vi.fn());

        expect(createAnnotation).toHaveBeenCalledWith(
            expect.objectContaining({ object_track_id: undefined, create_new_track: true }),
            expect.anything()
        );
    });

    it('does nothing when the current collection or sample is unavailable', async () => {
        await useCreateCuboidAnnotation({
            ...params,
            getCollectionId: () => undefined
        }).handleCreateCuboid(box, vi.fn());
        await useCreateCuboidAnnotation({
            ...params,
            getTickSampleId: () => undefined
        }).handleCreateCuboid(box, vi.fn());

        expect(requestLabel).not.toHaveBeenCalled();
        expect(createLabel).not.toHaveBeenCalled();
        expect(createAnnotation).not.toHaveBeenCalled();
    });

    it('does not create an annotation when class selection is cancelled', async () => {
        requestLabel.mockResolvedValue(null);

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, vi.fn());

        expect(createLabel).not.toHaveBeenCalled();
        expect(createAnnotation).not.toHaveBeenCalled();
        expect(updateLastAnnotationLabel).not.toHaveBeenCalled();
    });

    it('cancels creation when the tick changes while the class dialog is open', async () => {
        let sampleId = 'sample-1';
        requestLabel.mockImplementation(async () => {
            sampleId = 'sample-2';
            return { label: 'car' };
        });

        await useCreateCuboidAnnotation({
            ...params,
            getTickSampleId: () => sampleId
        }).handleCreateCuboid(box, vi.fn());

        expect(createAnnotation).not.toHaveBeenCalled();
    });

    it('cancels creation when editing ends while the class dialog is open', async () => {
        requestLabel.mockImplementation(async () => {
            isEditingMode.set(false);
            return { label: 'car' };
        });

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, vi.fn());

        expect(createLabel).not.toHaveBeenCalled();
        expect(createAnnotation).not.toHaveBeenCalled();
    });

    it('creates no class when editing ends while the labels load', async () => {
        labels.data = undefined as unknown as typeof labels.data;
        labels.refetch = vi.fn().mockImplementation(async () => {
            isEditingMode.set(false);
            return { data: [] };
        });

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, vi.fn());

        expect(createLabel).not.toHaveBeenCalled();
        expect(createAnnotation).not.toHaveBeenCalled();
    });

    it('cancels creation when editing ends and starts again while the class dialog is open', async () => {
        requestLabel.mockImplementation(async () => {
            isEditingMode.set(false);
            isEditingMode.set(true);
            return { label: 'car' };
        });

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, vi.fn());

        expect(createLabel).not.toHaveBeenCalled();
        expect(createAnnotation).not.toHaveBeenCalled();
    });

    it('cancels creation when editing ends during label lookup', async () => {
        createLabel.mockImplementation(async () => {
            isEditingMode.set(false);
            return { annotation_label_id: 'new-label' };
        });

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, vi.fn());

        expect(createAnnotation).not.toHaveBeenCalled();
    });

    it('cancels creation when the labels refetch fails', async () => {
        lastAnnotationLabel.set({ 'collection-1': 'car' });
        labels.data = undefined as unknown as typeof labels.data;
        labels.refetch = vi.fn().mockResolvedValue({ isError: true, data: undefined });

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, vi.fn());

        expect(labels.refetch).toHaveBeenCalledOnce();
        expect(createAnnotation).not.toHaveBeenCalled();
    });

    it('cancels creation when the tick or collection changes during label lookup', async () => {
        let sampleId = 'sample-1';
        let collectionId = 'collection-1';
        lastAnnotationLabel.set({ 'collection-1': 'car' });
        labels.data = undefined as unknown as typeof labels.data;
        labels.refetch = vi.fn().mockImplementation(async () => {
            sampleId = 'sample-2';
            collectionId = 'collection-2';
            return { data: [{ annotation_label_name: 'car', annotation_label_id: 'label-1' }] };
        });

        await useCreateCuboidAnnotation({
            ...params,
            getTickSampleId: () => sampleId,
            getCollectionId: () => collectionId
        }).handleCreateCuboid(box, vi.fn());

        expect(createAnnotation).not.toHaveBeenCalled();
    });

    it('waits for the labels query before deciding to create a new class', async () => {
        lastAnnotationLabel.set({ 'collection-1': 'car' });
        labels.data = undefined as unknown as typeof labels.data;
        labels.refetch = vi.fn().mockResolvedValue({
            data: [{ annotation_label_name: 'car', annotation_label_id: 'existing-label' }]
        });
        const onCreated = vi.fn();

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, onCreated);

        expect(labels.refetch).toHaveBeenCalledOnce();
        expect(createLabel).not.toHaveBeenCalled();
        expect(createAnnotation).toHaveBeenCalledWith(
            expect.objectContaining({ annotation_label_id: 'existing-label' }),
            expect.anything()
        );
    });

    it('shows an error when creating the annotation class fails', async () => {
        createLabel.mockRejectedValue(new Error('request failed'));

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, vi.fn());

        expect(toast.error).toHaveBeenCalledWith(
            'Failed to create annotation class. Please try again.'
        );
        expect(createAnnotation).not.toHaveBeenCalled();
    });

    it('shows the class error when the class cannot be created', async () => {
        lastAnnotationLabel.set({ 'collection-1': 'car' });
        createLabel.mockRejectedValue(new AnnotationClassNotAvailableError('car'));

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, vi.fn());

        expect(toast.error).toHaveBeenCalledTimes(1);
        expect(toast.error).toHaveBeenCalledWith(
            'Class "car" is no longer available. Choose another class.'
        );
        expect(createAnnotation).not.toHaveBeenCalled();
    });

    it('asks for a class again after the remembered class was rejected', async () => {
        lastAnnotationLabel.set({ 'collection-1': 'car' });
        createLabel.mockRejectedValue(new AnnotationClassNotAvailableError('car'));
        const { handleCreateCuboid } = useCreateCuboidAnnotation(params);

        await handleCreateCuboid(box, vi.fn());
        expect(requestLabel).not.toHaveBeenCalled();

        await handleCreateCuboid(box, vi.fn());
        expect(requestLabel).toHaveBeenCalledOnce();
    });

    it('shows an error when creating the cuboid fails', async () => {
        lastAnnotationLabel.set({ 'collection-1': 'car' });
        labels.data = [{ annotation_label_name: 'car', annotation_label_id: 'label-1' }];
        createAnnotation.mockRejectedValue(new Error('request failed'));

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, vi.fn());

        expect(toast.error).toHaveBeenCalledWith('Failed to create annotation. Please try again.');
    });

    it('reports refresh failure after saving the annotation', async () => {
        lastAnnotationLabel.set({ 'collection-1': 'car' });
        labels.data = [{ annotation_label_name: 'car', annotation_label_id: 'label-1' }];
        const onCreated = vi.fn().mockRejectedValue(new Error('refresh failed'));

        await useCreateCuboidAnnotation(params).handleCreateCuboid(box, onCreated);

        expect(createAnnotation).toHaveBeenCalledOnce();
        expect(onCreated).toHaveBeenCalledWith('annotation-1');
        expect(toast.error).toHaveBeenCalledWith(
            'Annotation created, but the workspace could not refresh. Please try again.'
        );
    });
});
