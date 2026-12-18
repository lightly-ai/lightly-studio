import { flushSync } from 'svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useSmartSelect } from './useSmartSelect.svelte';

const mocks = vi.hoisted(() => ({
    mutateAsync: vi.fn(),
    saveAnnotationPreviews: vi.fn(),
    toastError: vi.fn()
}));

vi.mock('@tanstack/svelte-query', () => ({
    createMutation: () => ({ mutateAsync: mocks.mutateAsync })
}));
vi.mock('#lib/hooks/index.ts', async () => ({
    isAnnotationSourceBlocked: (
        await import('#lib/hooks/useAnnotationTarget/annotationSourceGuard.ts')
    ).isAnnotationSourceBlocked,
    useSaveAnnotationPreviews: () => ({ saveAnnotationPreviews: mocks.saveAnnotationPreviews })
}));
vi.mock('svelte-sonner', () => ({ toast: { error: mocks.toastError } }));

const prediction = {
    bbox: { x: 0, y: 0, width: 1, height: 1 },
    segmentation_mask: [0, 1],
    score: null
};

const deferred = () => {
    let resolve: (value: unknown) => void = () => undefined;
    let reject: (error: unknown) => void = () => undefined;
    const promise = new Promise((res, rej) => {
        resolve = res;
        reject = rej;
    });
    return { promise, resolve, reject };
};

let cleanup = () => {};

const params = $state({ sampleId: 'sample-1' });

const setup = ({
    annotationClass = null,
    blockedReason = null
}: { annotationClass?: string | null; blockedReason?: string | null } = {}) => {
    params.sampleId = 'sample-1';
    let smartSelect!: ReturnType<typeof useSmartSelect>;
    cleanup = $effect.root(() => {
        smartSelect = useSmartSelect(() => ({
            collectionId: 'collection-1',
            sampleId: params.sampleId,
            saveAs: 'mask',
            annotationClass,
            annotationSource: 'source',
            annotationSourceBlockedReason: blockedReason,
            refetchSample: vi.fn(),
            onSaved: vi.fn()
        }));
    });
    flushSync();
    return smartSelect;
};

const point = { x: 0.5, y: 0.5, positive: true };

describe('useSmartSelect', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    afterEach(() => cleanup());

    it('requests a preview for a positive point', async () => {
        mocks.mutateAsync.mockResolvedValue({ prediction });
        const smartSelect = setup();

        smartSelect.addPoint({ x: 0.5, y: 0.5, positive: true }, null);

        await vi.waitFor(() => expect(smartSelect.preview).toEqual(prediction));
        expect(mocks.mutateAsync).toHaveBeenCalledWith({
            body: {
                collection_id: 'collection-1',
                sample_id: 'sample-1',
                points: [{ x: 0.5, y: 0.5, positive: true }]
            }
        });
    });

    it('drops a response and an error that arrive after a clear', async () => {
        const success = deferred();
        const failure = deferred();
        mocks.mutateAsync.mockReturnValueOnce(success.promise);
        mocks.mutateAsync.mockReturnValueOnce(failure.promise);
        const smartSelect = setup();

        smartSelect.addPoint({ x: 0.5, y: 0.5, positive: true }, null);
        smartSelect.clear();
        success.resolve({ prediction });
        smartSelect.selectBox({ x: 0, y: 0, width: 0.5, height: 0.5 });
        smartSelect.clear();
        failure.reject(new Error('provider failed'));
        await Promise.allSettled([success.promise, failure.promise]);

        expect(smartSelect.preview).toBeNull();
        expect(smartSelect.points).toEqual([]);
        expect(mocks.toastError).not.toHaveBeenCalled();
    });

    it('saves the preview with the hinted class and clears it', async () => {
        mocks.mutateAsync.mockResolvedValue({ prediction });
        mocks.saveAnnotationPreviews.mockImplementation(async ({ previews, onPreviewSaved }) =>
            onPreviewSaved(previews[0].preview)
        );
        const smartSelect = setup();
        smartSelect.addPoint({ x: 0.5, y: 0.5, positive: true }, 'cat');
        await vi.waitFor(() => expect(smartSelect.preview).not.toBeNull());

        await smartSelect.save();

        expect(mocks.saveAnnotationPreviews).toHaveBeenCalledWith(
            expect.objectContaining({
                sampleId: 'sample-1',
                saveAs: 'mask',
                annotationSource: 'source',
                previews: [{ preview: prediction, className: 'cat' }]
            })
        );
        expect(smartSelect.preview).toBeNull();
    });

    it('saves nothing while no annotation source can take new annotations', async () => {
        mocks.mutateAsync.mockResolvedValue({ prediction });
        const smartSelect = setup({ blockedReason: 'Pick where new annotations go.' });
        smartSelect.addPoint(point, 'cat');
        await vi.waitFor(() => expect(smartSelect.preview).not.toBeNull());

        await smartSelect.save();

        expect(mocks.saveAnnotationPreviews).not.toHaveBeenCalled();
        expect(mocks.toastError).toHaveBeenCalledWith('Pick where new annotations go.');
        expect(smartSelect.preview).toEqual(prediction);
    });

    it('saves the selected class even when its name is empty', async () => {
        mocks.mutateAsync.mockResolvedValue({ prediction });
        const smartSelect = setup({ annotationClass: '' });
        smartSelect.addPoint(point, 'cat');
        await vi.waitFor(() => expect(smartSelect.canSave).toBe(true));

        await smartSelect.save();

        expect(mocks.saveAnnotationPreviews).toHaveBeenCalledWith(
            expect.objectContaining({ previews: [{ preview: prediction, className: '' }] })
        );
    });

    it('drops the preview once a point is added, even if its request fails', async () => {
        mocks.mutateAsync
            .mockResolvedValueOnce({ prediction })
            .mockRejectedValueOnce(new Error('provider failed'));
        const smartSelect = setup();
        smartSelect.addPoint(point, null);
        await vi.waitFor(() => expect(smartSelect.canSave).toBe(true));

        smartSelect.addPoint({ ...point, x: 0.6 }, null);
        await vi.waitFor(() => expect(mocks.toastError).toHaveBeenCalled());
        await smartSelect.save();

        expect(smartSelect.preview).toBeNull();
        expect(smartSelect.canSave).toBe(false);
        expect(mocks.saveAnnotationPreviews).not.toHaveBeenCalled();
    });

    it('drops a box preview once a negative point is added', async () => {
        mocks.mutateAsync.mockResolvedValue({ prediction });
        const smartSelect = setup();
        smartSelect.selectBox({ x: 0, y: 0, width: 0.5, height: 0.5 });
        await vi.waitFor(() => expect(smartSelect.canSave).toBe(true));

        smartSelect.addPoint({ ...point, positive: false }, null);

        expect(smartSelect.preview).toBeNull();
        expect(mocks.mutateAsync).toHaveBeenCalledTimes(1);
    });

    it('drops a box response that arrives after a negative point', async () => {
        const box = deferred();
        mocks.mutateAsync.mockReturnValueOnce(box.promise);
        const smartSelect = setup();

        smartSelect.selectBox({ x: 0, y: 0, width: 0.5, height: 0.5 });
        smartSelect.addPoint({ ...point, positive: false }, null);
        box.resolve({ prediction });
        await box.promise;

        expect(smartSelect.preview).toBeNull();
        expect(smartSelect.canSave).toBe(false);
    });

    it('keeps the newest preview when an older response arrives late', async () => {
        const older = deferred();
        const newer = { ...prediction, score: 0.9 };
        mocks.mutateAsync.mockReturnValueOnce(older.promise).mockResolvedValueOnce({
            prediction: newer
        });
        const smartSelect = setup();

        smartSelect.addPoint(point, null);
        smartSelect.addPoint({ ...point, x: 0.6 }, null);
        await vi.waitFor(() => expect(smartSelect.preview).toEqual(newer));
        older.resolve({ prediction });
        await older.promise;

        expect(smartSelect.preview).toEqual(newer);
    });

    it('saves only once while a save is in flight', async () => {
        const saving = deferred();
        mocks.mutateAsync.mockResolvedValue({ prediction });
        mocks.saveAnnotationPreviews.mockReturnValue(saving.promise);
        const smartSelect = setup();
        smartSelect.addPoint(point, null);
        await vi.waitFor(() => expect(smartSelect.canSave).toBe(true));

        const first = smartSelect.save();
        const second = smartSelect.save();
        expect(smartSelect.canSave).toBe(false);
        expect(smartSelect.isSaving).toBe(true);
        saving.resolve(undefined);
        await Promise.all([first, second]);
        expect(smartSelect.isSaving).toBe(false);

        expect(mocks.saveAnnotationPreviews).toHaveBeenCalledTimes(1);
    });

    it('keeps the preview and reports the error when the save fails', async () => {
        mocks.mutateAsync.mockResolvedValue({ prediction });
        mocks.saveAnnotationPreviews.mockRejectedValue(new Error('create failed'));
        const smartSelect = setup();
        smartSelect.addPoint(point, null);
        await vi.waitFor(() => expect(smartSelect.preview).not.toBeNull());

        await smartSelect.save();

        expect(smartSelect.preview).toEqual(prediction);
        expect(smartSelect.canSave).toBe(true);
        expect(mocks.toastError).toHaveBeenCalledWith(
            'Could not save the annotation: create failed'
        );
    });

    it('keeps the preview when cleared during a failed save', async () => {
        const saving = deferred();
        mocks.mutateAsync.mockResolvedValue({ prediction });
        mocks.saveAnnotationPreviews.mockReturnValue(saving.promise);
        const smartSelect = setup();
        smartSelect.addPoint(point, null);
        await vi.waitFor(() => expect(smartSelect.canSave).toBe(true));

        const save = smartSelect.save();
        smartSelect.clear();
        saving.reject(new Error('create failed'));
        await save;

        expect(smartSelect.preview).toEqual(prediction);
        expect(smartSelect.canSave).toBe(true);
    });

    it('drops the box preview when a negative point follows a box', async () => {
        mocks.mutateAsync.mockResolvedValue({ prediction });
        const smartSelect = setup();
        smartSelect.selectBox({ x: 0, y: 0, width: 0.5, height: 0.5 });
        await vi.waitFor(() => expect(smartSelect.preview).toEqual(prediction));

        smartSelect.addPoint({ ...point, positive: false }, null);

        expect(smartSelect.preview).toBeNull();
        expect(smartSelect.needsPositivePoint).toBe(true);
        expect(mocks.mutateAsync).toHaveBeenCalledOnce();
    });

    it('drops the prompts and a pending response of a previous sample', async () => {
        const pending = deferred();
        mocks.mutateAsync.mockReturnValueOnce(pending.promise);
        const smartSelect = setup();

        smartSelect.addPoint(point, null);
        params.sampleId = 'sample-2';
        flushSync();
        pending.resolve({ prediction });
        await pending.promise;

        expect(smartSelect.points).toEqual([]);
        expect(smartSelect.preview).toBeNull();
    });

    it('drops a pending response once torn down', async () => {
        const pending = deferred();
        mocks.mutateAsync.mockReturnValueOnce(pending.promise);
        const smartSelect = setup();

        smartSelect.addPoint(point, null);
        cleanup();
        pending.reject(new Error('provider failed'));
        await pending.promise.catch(() => undefined);

        expect(mocks.toastError).not.toHaveBeenCalled();
    });
});
