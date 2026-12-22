import { writable } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import { HISTORY_REQUEST, type ReversibleAction } from '#lib/hooks/useReversibleActions.ts';
import { annotationIds } from '#lib/services/annotationIdMap.ts';
import type { CardRequest, MaskEditStore, MaskEdits } from '#lib/services/maskEditStore/index.ts';
import { applyMaskEdits } from '../applyMaskEdits';
import { useMoveAnnotationByCopy } from './useMoveAnnotationByCopy.svelte';

const mocks = vi.hoisted(() => ({
    create: vi.fn(),
    remove: vi.fn(),
    error: vi.fn(),
    labels: undefined as
        | { annotation_label_name: string; annotation_label_id: string }[]
        | undefined,
    sources: undefined as { collection_id: string; name: string }[] | undefined,
    undoActions: [] as ReversibleAction[],
    maskEditStore: undefined as unknown
}));
vi.mock('#lib/hooks/index.ts', () => ({
    useAnnotationLabels: () => ({
        get data() {
            return mocks.labels;
        }
    }),
    useAnnotationCollections: () => ({
        get data() {
            return mocks.sources;
        }
    }),
    useCreateAnnotation: () => ({ createAnnotation: mocks.create }),
    useDeleteAnnotation: () => ({ deleteAnnotation: mocks.remove }),
    useGlobalStorage: () => ({
        addReversibleAction: (action: ReversibleAction) => mocks.undoActions.push(action)
    })
}));
vi.mock('#lib/contexts/maskEditStore.ts', () => ({
    useMaskEditStore: () => mocks.maskEditStore
}));
vi.mock('svelte-sonner', () => ({ toast: { error: mocks.error } }));

const bounds = { x: 1, y: 2, width: 3, height: 4 };
const box: AnnotationView = {
    sample_id: 'original',
    parent_sample_id: 'image',
    annotation_collection_id: 'predictions',
    annotation_type: 'object_detection',
    annotation_label: { annotation_label_name: 'car' },
    confidence: 0.9,
    object_detection_details: bounds,
    created_at: new Date()
};

/** A store that sends the queued requests one after the other, and records the requests of each
 *  call. */
const provideStore = () => {
    const queueRequests = vi.fn((requests: CardRequest<unknown>[]) => {
        let previous: Promise<unknown> = Promise.resolve();
        return requests.map(({ send }) => (previous = previous.then(send)));
    });
    mocks.maskEditStore = writable({ queueRequests } as unknown as MaskEditStore);
    return { queueRequests };
};

const deletesOfEachCall = (queueRequests: ReturnType<typeof provideStore>['queueRequests']) =>
    queueRequests.mock.calls.map(([requests]) => requests.map(({ deletes }) => deletes));

describe('useMoveAnnotationByCopy', () => {
    beforeEach(() => {
        vi.resetAllMocks();
        annotationIds.reset();
        mocks.labels = [{ annotation_label_name: 'car', annotation_label_id: 'class' }];
        mocks.sources = [{ collection_id: 'predictions', name: 'predictions' }];
        mocks.undoActions = [];
        mocks.remove.mockResolvedValue(undefined);
        mocks.maskEditStore = undefined;
    });

    const moves = useMoveAnnotationByCopy(() => 'images');
    const refetch = vi.fn();
    const moveByCopy = (annotation: AnnotationView, sourceName: string) =>
        moves.moveByCopy(annotation, sourceName, refetch);
    const isMoving = () => moves.isMoving;
    /** A hook made after `provideStore`, as it reads the store's context at init. */
    const createMovesWithStore = () => useMoveAnnotationByCopy(() => 'images');

    it('queues the copy and the delete of the original in one step', async () => {
        const store = provideStore();
        mocks.create.mockResolvedValue({ sample_id: 'copy' });

        expect(await createMovesWithStore().moveByCopy(box, 'gt', refetch)).toBe('copy');

        expect(deletesOfEachCall(store.queueRequests)).toEqual([[undefined, 'original']]);
        expect(mocks.create).toHaveBeenCalledOnce();
        expect(mocks.remove).toHaveBeenCalledExactlyOnceWith(
            'original',
            'object_detection',
            'images'
        );
    });

    it('keeps the original when the copy fails', async () => {
        provideStore();
        mocks.create.mockRejectedValue(new Error('offline'));
        const storeMoves = createMovesWithStore();

        expect(await storeMoves.moveByCopy(box, 'gt', refetch)).toBeNull();

        expect(mocks.remove).not.toHaveBeenCalled();
        expect(mocks.error).toHaveBeenCalledExactlyOnceWith(
            'Could not move the annotation. Please try again.'
        );
        expect(storeMoves.isMoving).toBe(false);
        expect(mocks.undoActions).toEqual([]);
    });

    it('sends the creates and deletes of its undo and redo through the store', async () => {
        const store = provideStore();
        mocks.create
            .mockResolvedValueOnce({ sample_id: 'copy', annotation_type: 'object_detection' })
            .mockResolvedValueOnce({ sample_id: 'restored' })
            .mockResolvedValueOnce({ sample_id: 'copy-again' });
        await createMovesWithStore().moveByCopy(box, 'gt', refetch);
        // A navigation shares the next sample's store; the entry keeps the store of its action.
        const nextStore = provideStore();

        await mocks.undoActions[0].execute();
        await mocks.undoActions[0].redo?.();

        expect(deletesOfEachCall(store.queueRequests)).toEqual([
            [undefined, 'original'],
            [undefined],
            ['copy'],
            [undefined],
            ['restored']
        ]);
        expect(nextStore.queueRequests).not.toHaveBeenCalled();
        expect(mocks.remove).toHaveBeenLastCalledWith(
            'restored',
            'object_detection',
            'images',
            HISTORY_REQUEST
        );
    });

    it('sends the move, its undo and its redo to the collection of the action', async () => {
        provideStore();
        let collectionId = 'images';
        const storeMoves = useMoveAnnotationByCopy(() => collectionId);
        mocks.create
            .mockResolvedValueOnce({ sample_id: 'copy', annotation_type: 'object_detection' })
            .mockResolvedValueOnce({ sample_id: 'restored' })
            .mockResolvedValueOnce({ sample_id: 'copy-again' });

        const moved = storeMoves.moveByCopy(box, 'gt', refetch);
        collectionId = 'other';
        await moved;
        await mocks.undoActions[0].execute();
        await mocks.undoActions[0].redo?.();

        const collectionIds = [
            ...mocks.create.mock.calls.map((call) => call[1].collectionId),
            ...mocks.remove.mock.calls.map((call) => call[2])
        ];
        expect(collectionIds).toEqual(Array(6).fill('images'));
    });

    it('moves directly without a mask edit store', async () => {
        mocks.create.mockResolvedValue({ sample_id: 'copy' });

        expect(await moveByCopy(box, 'gt')).toBe('copy');

        expect(mocks.remove).toHaveBeenCalledExactlyOnceWith(
            'original',
            'object_detection',
            'images'
        );
    });

    it('copies the box into the source, then deletes the original', async () => {
        mocks.create.mockResolvedValue({ sample_id: 'copy' });

        expect(await moveByCopy(box, 'gt')).toBe('copy');

        expect(mocks.create).toHaveBeenCalledWith(
            {
                annotation_label_id: 'class',
                annotation_type: 'object_detection',
                annotation_collection_name: 'gt',
                parent_sample_id: 'image',
                ...bounds
            },
            { collectionId: 'images' }
        );
        expect(mocks.remove).toHaveBeenCalledWith('original', 'object_detection', 'images');
        expect(mocks.create.mock.invocationCallOrder[0]).toBeLessThan(
            mocks.remove.mock.invocationCallOrder[0]
        );
    });

    it('keeps the attribute values, also the values from an earlier frame', async () => {
        mocks.create.mockResolvedValue({ sample_id: 'copy' });

        await moveByCopy(
            {
                ...box,
                attribute_values: [
                    {
                        attribute: { attribute_id: 'visibility', name: 'visibility' },
                        option: { attribute_option_id: 'good', name: 'good' },
                        source: 'set'
                    },
                    {
                        attribute: { attribute_id: 'parked', name: 'parked' },
                        option: { attribute_option_id: 'yes', name: 'yes' },
                        source: 'inherited'
                    }
                ]
            },
            'gt'
        );

        expect(mocks.create).toHaveBeenCalledExactlyOnceWith(
            expect.objectContaining({
                annotation_collection_name: 'gt',
                attribute_values: [
                    { attribute_id: 'visibility', attribute_option_id: 'good' },
                    { attribute_id: 'parked', attribute_option_id: 'yes' }
                ]
            }),
            { collectionId: 'images' }
        );
    });

    it('keeps the segmentation mask', async () => {
        mocks.create.mockResolvedValue({ sample_id: 'copy' });
        const mask: AnnotationView = {
            ...box,
            annotation_type: 'segmentation_mask',
            object_detection_details: undefined,
            segmentation_details: { ...bounds, segmentation_mask: [0, 2, 3] }
        };

        await moveByCopy(mask, 'gt');

        expect(mocks.create).toHaveBeenCalledWith(
            expect.objectContaining({
                annotation_type: 'segmentation_mask',
                ...bounds,
                segmentation_mask: [0, 2, 3]
            }),
            { collectionId: 'images' }
        );
    });

    it('moves an annotation with its current mask', async () => {
        provideStore();
        mocks.create.mockResolvedValue({ sample_id: 'copy' });
        const cached: AnnotationView = {
            ...box,
            annotation_type: 'segmentation_mask',
            object_detection_details: undefined,
            segmentation_details: { ...bounds, segmentation_mask: [0, 2, 3] }
        };
        // A stroke still queued in the store.
        const edits: MaskEdits = new Map([
            [
                'original',
                {
                    kind: 'mask',
                    pixels: new Uint8Array(5),
                    encoded: { rle: [1, 3, 1], boundingBox: { x: 2, y: 2, width: 3, height: 1 } },
                    origin: { kind: 'existing', annotation: cached }
                }
            ]
        ]);
        const [shown] = applyMaskEdits([cached], edits);

        await createMovesWithStore().moveByCopy(shown, 'gt', refetch);

        expect(mocks.create).toHaveBeenCalledWith(
            expect.objectContaining({
                x: 2,
                y: 2,
                width: 3,
                height: 1,
                segmentation_mask: [1, 3, 1]
            }),
            { collectionId: 'images' }
        );
    });

    it('moves a polygon with its vertices', async () => {
        mocks.create.mockResolvedValue({ sample_id: 'copy', annotation_type: 'polygon' });
        const polygons: [number, number][][] = [
            [
                [0, 0],
                [10, 0],
                [10, 10]
            ]
        ];
        const polygon: AnnotationView = {
            ...box,
            annotation_type: 'polygon',
            object_detection_details: undefined,
            polygon_details: { ...bounds, polygons }
        };

        await moveByCopy(polygon, 'gt');
        expect(mocks.create).toHaveBeenLastCalledWith(
            expect.objectContaining({
                annotation_type: 'polygon',
                annotation_collection_name: 'gt',
                polygons
            }),
            { collectionId: 'images' }
        );

        await mocks.undoActions[0].execute();
        expect(mocks.create).toHaveBeenLastCalledWith(
            expect.objectContaining({
                annotation_type: 'polygon',
                annotation_collection_name: 'predictions',
                polygons
            }),
            { ...HISTORY_REQUEST, collectionId: 'images' }
        );
    });

    it('moves a cuboid out of its track, and undo puts the original back in the track', async () => {
        mocks.create.mockResolvedValue({ sample_id: 'copy', annotation_type: 'cuboid_3d' });
        const cuboid: AnnotationView = {
            ...box,
            annotation_type: 'cuboid_3d',
            object_detection_details: undefined,
            cuboid_3d_details: {
                frame_id: 'frame',
                px: 1,
                py: 2,
                pz: 3,
                qx: 0,
                qy: 0,
                qz: 0,
                qw: 1,
                sx: 4,
                sy: 5,
                sz: 6
            },
            object_track_id: 'track'
        };

        await moveByCopy(cuboid, 'gt');
        const copyInput = mocks.create.mock.lastCall?.[0];
        expect(copyInput).toMatchObject({ cuboid_3d: cuboid.cuboid_3d_details });
        expect(copyInput.object_track_id).toBeUndefined();

        await mocks.undoActions[0].execute();
        expect(mocks.create).toHaveBeenLastCalledWith(
            expect.objectContaining({
                annotation_collection_name: 'predictions',
                cuboid_3d: cuboid.cuboid_3d_details,
                object_track_id: 'track'
            }),
            { ...HISTORY_REQUEST, collectionId: 'images' }
        );
    });

    it('deletes nothing when the copy fails', async () => {
        mocks.create.mockRejectedValue(new Error('offline'));

        expect(await moveByCopy(box, 'gt')).toBeNull();

        expect(mocks.remove).not.toHaveBeenCalled();
        expect(mocks.error).toHaveBeenCalledExactlyOnceWith(
            'Could not move the annotation. Please try again.'
        );
    });

    it('keeps the copy when the original cannot be deleted', async () => {
        mocks.create.mockResolvedValue({ sample_id: 'copy' });
        mocks.remove.mockRejectedValue(new Error('offline'));

        expect(await moveByCopy(box, 'gt')).toBe('copy');

        expect(mocks.error).toHaveBeenCalledExactlyOnceWith(
            'Copied to gt, but the original is still there.'
        );
    });

    it('moves once while a move is in flight', async () => {
        let finishCopy!: (value: { sample_id: string }) => void;
        mocks.create.mockReturnValue(new Promise((resolve) => (finishCopy = resolve)));

        const first = moveByCopy(box, 'gt');
        const second = moveByCopy(box, 'gt');
        expect(isMoving()).toBe(true);
        finishCopy({ sample_id: 'copy' });

        expect(await second).toBeNull();
        expect(await first).toBe('copy');
        expect(mocks.create).toHaveBeenCalledOnce();
        expect(mocks.remove).toHaveBeenCalledOnce();
        expect(isMoving()).toBe(false);
    });

    it('copies nothing while the classes load', async () => {
        mocks.labels = undefined;

        expect(await moveByCopy(box, 'gt')).toBeNull();

        expect(mocks.create).not.toHaveBeenCalled();
        expect(mocks.remove).not.toHaveBeenCalled();
    });

    it('adds an undo that puts the original back in its source and deletes the copy', async () => {
        mocks.create.mockResolvedValue({ sample_id: 'copy', annotation_type: 'object_detection' });
        await moveByCopy(box, 'gt');
        mocks.create.mockClear();
        mocks.remove.mockClear();

        await mocks.undoActions[0].execute();

        expect(mocks.create).toHaveBeenCalledExactlyOnceWith(
            expect.objectContaining({ annotation_collection_name: 'predictions', ...bounds }),
            { ...HISTORY_REQUEST, collectionId: 'images' }
        );
        expect(mocks.remove).toHaveBeenCalledExactlyOnceWith(
            'copy',
            'object_detection',
            'images',
            HISTORY_REQUEST
        );
        expect(refetch).toHaveBeenCalled();
    });

    it('adds an undo that restores the set attribute values of the original', async () => {
        mocks.create.mockResolvedValue({ sample_id: 'copy', annotation_type: 'object_detection' });
        await moveByCopy(
            {
                ...box,
                attribute_values: [
                    {
                        attribute: { attribute_id: 'visibility', name: 'visibility' },
                        option: { attribute_option_id: 'good', name: 'good' },
                        source: 'set'
                    },
                    {
                        attribute: { attribute_id: 'parked', name: 'parked' },
                        option: { attribute_option_id: 'yes', name: 'yes' },
                        source: 'inherited'
                    }
                ]
            },
            'gt'
        );
        mocks.create.mockClear();

        await mocks.undoActions[0].execute();

        expect(mocks.create).toHaveBeenCalledExactlyOnceWith(
            expect.objectContaining({
                attribute_values: [{ attribute_id: 'visibility', attribute_option_id: 'good' }]
            }),
            { ...HISTORY_REQUEST, collectionId: 'images' }
        );
    });

    it('adds an undo that only deletes the copy when the original stayed', async () => {
        mocks.create.mockResolvedValue({ sample_id: 'copy', annotation_type: 'object_detection' });
        mocks.remove.mockRejectedValueOnce(new Error('offline'));
        await moveByCopy(box, 'gt');
        mocks.create.mockClear();

        await mocks.undoActions[0].execute();

        expect(mocks.create).not.toHaveBeenCalled();
        expect(mocks.remove).toHaveBeenLastCalledWith(
            'copy',
            'object_detection',
            'images',
            HISTORY_REQUEST
        );
    });

    it('adds no undo when the copy fails', async () => {
        mocks.create.mockRejectedValue(new Error('offline'));

        await moveByCopy(box, 'gt');

        expect(mocks.undoActions).toEqual([]);
    });

    it('copies nothing while the sources load', async () => {
        mocks.sources = undefined;

        expect(await moveByCopy(box, 'gt')).toBeNull();

        expect(mocks.create).not.toHaveBeenCalled();
    });
});
