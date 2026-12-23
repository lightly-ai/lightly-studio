import { beforeEach, describe, expect, it, vi } from 'vitest';
import { get, writable, type Writable } from 'svelte/store';
import { toast } from 'svelte-sonner';
import type { AnnotationLabelTable } from '#lib/api/lightly_studio_local/index.ts';
import type { AnnotationLabelContext } from '#lib/contexts/SampleDetailsAnnotation.svelte.ts';
import { useGlobalStorage } from '#lib/hooks/index.ts';
import { resetPickedClassesForTests } from '#lib/hooks/useStickyClass/useStickyClass.ts';
import type { MaskEditStore, MaskStroke } from '#lib/services/maskEditStore/index.ts';
import {
    createTestStore,
    flushPromises,
    maskFromBits,
    segmentation
} from '#lib/services/maskEditStore/tests/maskEditStore.testHelpers.ts';
import { useCommitMaskStroke } from './useCommitMaskStroke';

type LabelList = Pick<AnnotationLabelTable, 'annotation_label_name'>[];

const { mocks } = vi.hoisted(() => ({
    mocks: {
        storeContext: undefined as Writable<MaskEditStore> | undefined,
        context: {} as AnnotationLabelContext,
        labels: {
            data: undefined as LabelList | undefined,
            refetch: (() => Promise.resolve({ data: undefined })) as () => Promise<{
                data: LabelList | undefined;
            }>
        },
        destroyCallbacks: [] as (() => void)[]
    }
}));

vi.mock('#lib/contexts/maskEditStore.ts', () => ({
    useMaskEditStore: () => mocks.storeContext
}));
vi.mock('#lib/contexts/SampleDetailsAnnotation.svelte.ts', () => ({
    useAnnotationLabelContext: () => ({ context: mocks.context })
}));
vi.mock('#lib/hooks/useAnnotationLabels/useAnnotationLabels.ts', () => ({
    useAnnotationLabels: () => mocks.labels
}));
vi.mock('svelte', async (importOriginal) => ({
    ...(await importOriginal<typeof import('svelte')>()),
    onDestroy: (callback: () => void) => mocks.destroyCallbacks.push(callback)
}));
vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn(), success: vi.fn() } }));

const COLLECTION_ID = 'collection-1';

const brushStroke = (bits: string): MaskStroke => ({
    tool: 'brush',
    mode: 'add',
    pixels: maskFromBits(bits)
});

/** A promise and the functions that settle it. */
function deferred<T>() {
    let resolve!: (value: T) => void;
    const promise = new Promise<T>((settle) => {
        resolve = settle;
    });
    return { promise, resolve };
}

function setup({
    requestLabel = vi.fn(async () => null as { label: string } | null)
}: { requestLabel?: () => Promise<{ label: string } | null> } = {}) {
    const testStore = createTestStore([segmentation('a', '1000'), segmentation('b', '0011')]);
    mocks.storeContext = writable(testStore.store);
    const commitStroke = useCommitMaskStroke({
        getCollectionId: () => COLLECTION_ID,
        requestLabel
    });
    return { ...testStore, commitStroke, requestLabel };
}

const unmount = () => mocks.destroyCallbacks.forEach((callback) => callback());

describe('useCommitMaskStroke', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mocks.destroyCallbacks.length = 0;
        mocks.context = {
            lockedAnnotationIds: new Set(),
            annotationSource: 'predictions',
            annotationSourceBlockedReason: null,
            isOnAnnotationDetailsView: false
        };
        mocks.labels.data = [{ annotation_label_name: 'cat' }];
        mocks.labels.refetch = () => Promise.resolve({ data: mocks.labels.data });
        useGlobalStorage().lastAnnotationLabel.set({});
        resetPickedClassesForTests();
    });

    it('throws at setup outside a sample details panel', () => {
        mocks.storeContext = undefined;

        expect(() =>
            useCommitMaskStroke({ getCollectionId: () => COLLECTION_ID, requestLabel: vi.fn() })
        ).toThrow(/mask edit store/);
    });

    it('hands the stroke to the store at once for a selected annotation', () => {
        const { store, api, commitStroke } = setup();
        mocks.context.lockedAnnotationIds = new Set(['b']);
        const handle = commitStroke.begin();

        const outcome = commitStroke.commit(brushStroke('1111'), handle, 'a');

        expect(outcome).toEqual({ kind: 'applied', annotationId: 'a' });
        // `b` is locked, so the stroke doesn't take its pixels.
        expect(Array.from(store.currentMask('a')!)).toEqual([1, 1, 0, 0]);
        expect(api.calls).toMatchObject([{ kind: 'update', id: 'a', bits: '1100' }]);
    });

    it.each([
        { isOnAnnotationDetailsView: false, otherMask: [0, 0, 0, 0] },
        { isOnAnnotationDetailsView: true, otherMask: [0, 0, 1, 1] }
    ])(
        'trims the other annotations except on the annotation details page (details page: $isOnAnnotationDetailsView)',
        ({ isOnAnnotationDetailsView, otherMask }) => {
            const { store, commitStroke } = setup();
            mocks.context.isOnAnnotationDetailsView = isOnAnnotationDetailsView;

            commitStroke.commit(brushStroke('1111'), commitStroke.begin(), 'a');

            expect(Array.from(store.currentMask('a')!)).toEqual([1, 1, 1, 1]);
            expect(Array.from(store.currentMask('b')!)).toEqual(otherMask);
        }
    );

    it('uses the sticky class for a new annotation', async () => {
        const { api, commitStroke, requestLabel } = setup();
        useGlobalStorage().lastAnnotationLabel.set({ [COLLECTION_ID]: 'cat' });

        const outcome = await commitStroke.commit(brushStroke('0110'), commitStroke.begin(), null);

        expect(outcome).toMatchObject({ kind: 'applied' });
        expect(requestLabel).not.toHaveBeenCalled();
        expect(api.calls[0]).toMatchObject({
            kind: 'create',
            origin: { kind: 'new', labelName: 'cat', annotationSource: 'predictions' }
        });
    });

    it('asks for a class when there is no sticky class, and stops on cancel', async () => {
        const requestLabel = vi
            .fn<() => Promise<{ label: string } | null>>()
            .mockResolvedValueOnce({ label: 'dog' })
            .mockResolvedValueOnce(null);
        const { api, commitStroke } = setup({ requestLabel });

        await commitStroke.commit(brushStroke('0110'), commitStroke.begin(), null);
        expect(api.calls[0]).toMatchObject({ kind: 'create', origin: { labelName: 'dog' } });
        expect(get(useGlobalStorage().lastAnnotationLabel)[COLLECTION_ID]).toBe('dog');

        useGlobalStorage().lastAnnotationLabel.set({});
        const outcome = await commitStroke.commit(brushStroke('1000'), commitStroke.begin(), null);
        expect(outcome).toBeNull();
        expect(api.calls).toHaveLength(1);
    });

    it('stops before the store when the annotation source guard blocks', async () => {
        const { store, api, commitStroke, requestLabel } = setup();
        mocks.context.annotationSourceBlockedReason = 'Pick an annotation source.';

        const outcome = await commitStroke.commit(brushStroke('0110'), commitStroke.begin(), null);

        expect(outcome).toBeNull();
        expect(toast.error).toHaveBeenCalledWith('Pick an annotation source.');
        expect(requestLabel).not.toHaveBeenCalled();
        expect(api.calls).toHaveLength(0);
        expect(get(store.isBusy)).toBe(false);
    });

    it('shows "Could not load annotation classes. Please try again." when the list fails to load, before any class picker', async () => {
        const requestLabel = vi.fn(async () => ({ label: 'cat' }));
        const { api, commitStroke } = setup({ requestLabel });
        mocks.labels.data = undefined;
        mocks.labels.refetch = () => Promise.resolve({ data: undefined });

        const outcome = await commitStroke.commit(brushStroke('0110'), commitStroke.begin(), null);

        expect(outcome).toBeNull();
        expect(toast.error).toHaveBeenCalledWith(
            'Could not load annotation classes. Please try again.'
        );
        expect(requestLabel).not.toHaveBeenCalled();
        expect(api.calls).toHaveLength(0);
    });

    it('reads the current mask of a created annotation that is not in the cache yet', async () => {
        const { api, cache, commitStroke } = setup();
        useGlobalStorage().lastAnnotationLabel.set({ [COLLECTION_ID]: 'cat' });

        const outcome = await commitStroke.commit(brushStroke('0110'), commitStroke.begin(), null);

        const createdId = outcome?.kind === 'applied' ? outcome.annotationId : '';
        expect(Array.from(commitStroke.currentMask(createdId)!)).toEqual([0, 1, 1, 0]);
        expect(commitStroke.currentMask(null)).toBeNull();

        await api.respond({ sample_id: 'created' });

        expect(cache.annotations.some((annotation) => annotation.sample_id === 'created')).toBe(
            false
        );
        expect(Array.from(commitStroke.currentMask('created')!)).toEqual([0, 1, 1, 0]);
    });

    it('keeps the store busy while the class list loads or the picker is open', async () => {
        const labelsLoad = deferred<{ data: LabelList | undefined }>();
        const pick = deferred<{ label: string } | null>();
        const { store, api, commitStroke } = setup({ requestLabel: () => pick.promise });
        mocks.labels.data = undefined;
        mocks.labels.refetch = () => labelsLoad.promise;

        const committing = commitStroke.commit(brushStroke('0110'), commitStroke.begin(), null);

        expect(get(store.isBusy)).toBe(true);
        labelsLoad.resolve({ data: [{ annotation_label_name: 'cat' }] });
        await flushPromises();
        expect(get(store.isBusy)).toBe(true);
        pick.resolve({ label: 'cat' });
        expect(await committing).toMatchObject({ kind: 'applied' });
        // The create, then the trim of `b`.
        await api.respond({ sample_id: 'created' });
        await api.respond();
        // The hand-over left no stroke open.
        expect(get(store.isBusy)).toBe(false);
    });

    it('closes the open stroke when the user cancels or a guard stops it', async () => {
        const { store, commitStroke } = setup();

        expect(
            await commitStroke.commit(brushStroke('0110'), commitStroke.begin(), null)
        ).toBeNull();
        expect(get(store.isBusy)).toBe(false);

        mocks.labels.data = undefined;
        mocks.labels.refetch = () => Promise.resolve({ data: undefined });
        useGlobalStorage().lastAnnotationLabel.set({ [COLLECTION_ID]: 'cat' });
        expect(
            await commitStroke.commit(brushStroke('0110'), commitStroke.begin(), null)
        ).toBeNull();
        expect(get(store.isBusy)).toBe(false);
    });

    it('closes its open strokes when the tool unmounts, and sends nothing when the class arrives later', async () => {
        const pick = deferred<{ label: string } | null>();
        const { store, api, commitStroke } = setup({ requestLabel: () => pick.promise });
        const committing = commitStroke.commit(brushStroke('0110'), commitStroke.begin(), null);
        await flushPromises();

        unmount();

        expect(get(store.isBusy)).toBe(false);
        pick.resolve({ label: 'cat' });
        expect(await committing).toBeNull();
        expect(api.calls).toHaveLength(0);
        expect(get(store.edits).size).toBe(0);
        expect(get(useGlobalStorage().lastAnnotationLabel)[COLLECTION_ID]).toBeUndefined();
    });

    it('opens no class picker when the tool unmounts while the class list loads', async () => {
        const labelsLoad = deferred<{ data: LabelList | undefined }>();
        const requestLabel = vi.fn(async () => ({ label: 'cat' }));
        const { api, commitStroke } = setup({ requestLabel });
        mocks.labels.data = undefined;
        mocks.labels.refetch = () => labelsLoad.promise;
        const committing = commitStroke.commit(brushStroke('0110'), commitStroke.begin(), null);

        unmount();
        labelsLoad.resolve({ data: [{ annotation_label_name: 'cat' }] });

        expect(await committing).toBeNull();
        expect(requestLabel).not.toHaveBeenCalled();
        expect(api.calls).toHaveLength(0);
    });

    it('hands a stroke to the store of pointer down, also after the sample changed', async () => {
        const { store, commitStroke } = setup();
        useGlobalStorage().lastAnnotationLabel.set({ [COLLECTION_ID]: 'cat' });
        const handle = commitStroke.begin();
        const nextStore = createTestStore([segmentation('a', '1100')]);
        mocks.storeContext!.set(nextStore.store);

        const outcome = commitStroke.commit(brushStroke('0111'), handle, 'a');

        expect(outcome).toEqual({ kind: 'applied', annotationId: 'a' });
        expect(Array.from(store.currentMask('a')!)).toEqual([1, 1, 1, 1]);
        expect(get(nextStore.store.edits).size).toBe(0);

        const nextHandle = commitStroke.begin();
        nextStore.store.destroy();
        expect(commitStroke.commit(brushStroke('0110'), nextHandle, 'a')).toEqual({
            kind: 'refused'
        });
        expect(nextStore.api.calls).toHaveLength(0);
    });

    it('opens no class picker for a new annotation on a closed store', async () => {
        const requestLabel = vi.fn(async () => ({ label: 'cat' }));
        const { store, commitStroke } = setup({ requestLabel });
        const handle = commitStroke.begin();
        store.destroy();

        expect(await commitStroke.commit(brushStroke('0110'), handle, null)).toBeNull();
        expect(requestLabel).not.toHaveBeenCalled();
    });
});
