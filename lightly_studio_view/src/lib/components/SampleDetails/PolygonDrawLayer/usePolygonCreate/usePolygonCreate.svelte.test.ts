import { render } from '@testing-library/svelte';
import { tick } from 'svelte';
import { get } from 'svelte/store';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { usePendingBoxClass } from '#lib/hooks/index.ts';
import type { PolygonPoint } from '#lib/utils/index.ts';
import UsePolygonCreateHarness from './UsePolygonCreateHarness.test.svelte';
import type { usePolygonCreate } from './usePolygonCreate.svelte';

const mocks = vi.hoisted(() => ({
    createAnnotation: vi.fn(),
    setAnnotationId: vi.fn(),
    setLastCreatedAnnotationId: vi.fn(),
    addReversibleAction: vi.fn(),
    toastError: vi.fn(),
    stickyClass: { current: 'car' as string | undefined }
}));

vi.mock('svelte-sonner', () => ({ toast: { success: vi.fn(), error: mocks.toastError } }));
vi.mock('$app/state', () => ({ page: { params: { dataset_id: 'dataset-1' } } }));
vi.mock('#lib/hooks/index.ts', async (importOriginal) => ({
    ...((await importOriginal()) as object),
    useAnnotationLabelContext: () => ({
        context: { isDrawing: false },
        setAnnotationId: mocks.setAnnotationId,
        setLastCreatedAnnotationId: mocks.setLastCreatedAnnotationId
    }),
    useStickyClassName: () => mocks.stickyClass,
    useAnnotationLabels: () => ({
        data: [{ annotation_label_name: 'car', annotation_label_id: 'label-car' }],
        refetch: vi.fn()
    }),
    useCreateLabel: () => ({ createLabel: vi.fn() }),
    useCreateAnnotation: () => ({ createAnnotation: mocks.createAnnotation }),
    useDeleteAnnotation: () => ({ deleteAnnotation: vi.fn() }),
    useCollectionWithChildren: () => ({ refetch: vi.fn() }),
    useGlobalStorage: () => ({ addReversibleAction: mocks.addReversibleAction })
}));

const VERTICES: PolygonPoint[] = [
    [10, 10],
    [50, 10],
    [50, 50]
];

const createdPolygon = { sample_id: 'polygon-new', annotation_type: 'polygon' };

const renderHook = (props: { onPendingChange?: () => void } = {}) => {
    let polygonCreate!: ReturnType<typeof usePolygonCreate>;
    const view = render(UsePolygonCreateHarness, {
        sampleId: 'sample-1',
        annotations: [],
        refetch: vi.fn(),
        ...props,
        onReady: (result) => (polygonCreate = result)
    });
    return { ...view, polygonCreate };
};

// Resolves the save only when the test calls `finish`.
const holdCreate = () => {
    let finish: (annotation: typeof createdPolygon) => void = () => {};
    mocks.createAnnotation.mockReturnValue(
        new Promise((resolve) => {
            finish = resolve;
        })
    );
    return () => finish(createdPolygon);
};

describe('usePolygonCreate', () => {
    beforeEach(() => {
        mocks.createAnnotation.mockReset().mockResolvedValue(createdPolygon);
        mocks.setAnnotationId.mockClear();
        mocks.setLastCreatedAnnotationId.mockClear();
        mocks.addReversibleAction.mockClear();
        mocks.toastError.mockClear();
        mocks.stickyClass.current = 'car';
    });
    afterEach(() => usePendingBoxClass().cancel());

    it('creates a polygon with the sticky class, selects it and adds an undo entry', async () => {
        const { polygonCreate } = renderHook();

        await polygonCreate.createPolygon(VERTICES);

        expect(mocks.createAnnotation).toHaveBeenCalledExactlyOnceWith({
            parent_sample_id: 'sample-1',
            annotation_type: 'polygon',
            annotation_label_id: 'label-car',
            annotation_collection_name: undefined,
            polygons: [VERTICES]
        });
        expect(mocks.setAnnotationId).toHaveBeenCalledWith('polygon-new');
        expect(mocks.setLastCreatedAnnotationId).toHaveBeenCalledWith('polygon-new');
        expect(mocks.addReversibleAction).toHaveBeenCalledOnce();
    });

    it('keeps the polygon pending and reports a pending change while it is saved', async () => {
        const finishCreate = holdCreate();
        const onPendingChange = vi.fn();
        const { polygonCreate } = renderHook({ onPendingChange });

        const creating = polygonCreate.createPolygon(VERTICES);

        expect(get(polygonCreate.pendingPolygons).map((pending) => pending.shape)).toEqual([
            VERTICES
        ]);
        await vi.waitFor(() =>
            expect(onPendingChange).toHaveBeenLastCalledWith(
                expect.objectContaining({ isPending: true })
            )
        );
        finishCreate();
        await creating;
        expect(onPendingChange).toHaveBeenLastCalledWith(
            expect.objectContaining({ isPending: false })
        );
    });

    it('a failed save removes the pending polygon and shows an error', async () => {
        const consoleError = vi.spyOn(console, 'error').mockImplementation(() => {});
        mocks.createAnnotation.mockRejectedValue(new Error('network'));
        const { polygonCreate } = renderHook();

        await polygonCreate.createPolygon(VERTICES);

        expect(mocks.toastError).toHaveBeenCalledWith(
            'Failed to create annotation. Please try again.'
        );
        expect(get(polygonCreate.pendingPolygons)).toEqual([]);
        expect(mocks.addReversibleAction).not.toHaveBeenCalled();
        consoleError.mockRestore();
    });

    it('without a sticky class the polygon waits for a class picked at its box', async () => {
        mocks.stickyClass.current = undefined;
        const { polygonCreate } = renderHook();

        const creating = polygonCreate.createPolygon(VERTICES);

        const { request, resolve } = usePendingBoxClass();
        expect(get(request)?.bbox).toEqual({ x: 10, y: 10, width: 40, height: 40 });
        expect(mocks.createAnnotation).not.toHaveBeenCalled();
        resolve('car');
        await creating;
        expect(mocks.createAnnotation).toHaveBeenCalledWith(
            expect.objectContaining({ annotation_label_id: 'label-car', polygons: [VERTICES] })
        );
    });

    it('a sample change cancels the class request', async () => {
        mocks.stickyClass.current = undefined;
        const { polygonCreate, rerender } = renderHook();

        const creating = polygonCreate.createPolygon(VERTICES);
        await rerender({ sampleId: 'sample-2' });
        await creating;

        expect(get(usePendingBoxClass().request)).toBeNull();
        expect(get(polygonCreate.pendingPolygons)).toEqual([]);
        expect(mocks.createAnnotation).not.toHaveBeenCalled();
    });

    it('a polygon created after the sample changed is not selected', async () => {
        const finishCreate = holdCreate();
        const { polygonCreate, rerender } = renderHook();

        const creating = polygonCreate.createPolygon(VERTICES);
        await vi.waitFor(() => expect(mocks.createAnnotation).toHaveBeenCalled());
        await rerender({ sampleId: 'sample-2' });
        finishCreate();
        await creating;
        await tick();

        expect(mocks.setAnnotationId).not.toHaveBeenCalledWith('polygon-new');
    });
});
