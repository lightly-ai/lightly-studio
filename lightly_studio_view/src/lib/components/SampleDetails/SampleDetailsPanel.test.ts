import { fireEvent, render } from '@testing-library/svelte';
import { createRawSnippet, flushSync } from 'svelte';
import { get, writable, type Writable } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import { onNavigate } from '$app/navigation';
import { useReversibleActions } from '#lib/hooks/index.ts';
import type {
    AnnotationsCache,
    MaskEdit,
    MaskEditStore,
    MaskEdits
} from '#lib/services/maskEditStore/index.ts';

type CreateMaskEditStoreParams = Parameters<
    typeof import('#lib/services/maskEditStore/index.ts').createMaskEditStore
>[0];
interface FakeMaskEditStore {
    params: CreateMaskEditStoreParams;
    destroy: ReturnType<typeof vi.fn>;
    edits: Writable<MaskEdits>;
}

const { createdStores, forScope, refetchRootCollection, pageParams } = vi.hoisted(() => ({
    createdStores: [] as FakeMaskEditStore[],
    forScope: vi.fn((scope: { collectionId: string; datasetId: string }) => ({ scope })),
    refetchRootCollection: vi.fn(),
    pageParams: { dataset_id: 'dataset-1' }
}));

vi.mock('#lib/services/maskEditStore/createMaskEditStore.ts', () => ({
    createMaskEditStore: (params: CreateMaskEditStoreParams) => {
        const store = { params, destroy: vi.fn(), edits: writable<MaskEdits>(new Map()) };
        createdStores.push(store);
        return store;
    }
}));
vi.mock('#lib/hooks/useMaskEditApi/useMaskEditApi.ts', () => ({ useMaskEditApi: () => forScope }));
vi.mock('#lib/hooks/useCollection/useCollection.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/hooks/useCollection/useCollection.ts')>()),
    useCollectionWithChildren: () => ({ refetch: refetchRootCollection })
}));

const mockToolbarContext: {
    status: string;
    panFrom?: string;
    brush: { mode: string; size: number };
} = { status: 'cursor', brush: { mode: 'brush', size: 100 } };
const lastAnnotationBrushDiameter = writable<Record<string, number>>({});

const mockAnnotationLabelContext: Record<string, unknown> = {};
const isEditingMode = writable(false);
const isSampleDetailsSidePanelCollapsed = writable(false);
const toggleSampleSelection = vi.fn();
const handleEscape = vi.fn();
const deleteWithUndo = vi.fn().mockResolvedValue(true);
let userRole: string | undefined = 'labeler';
vi.mock('#lib/contexts/SampleDetailsToolbar.svelte.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/contexts/SampleDetailsToolbar.svelte.ts')>()),
    createSampleDetailsToolbarContext: () => mockToolbarContext,
    useSampleDetailsToolbarContext: () => ({
        context: mockToolbarContext,
        setStatus: (status: string) => {
            mockToolbarContext.status = status;
        },
        setBrushSize: (size: number) => {
            mockToolbarContext.brush.size = size;
        }
    })
}));

vi.mock('#lib/contexts/SampleDetailsAnnotation.svelte.ts', () => ({
    createAnnotationLabelContext: (initial: Record<string, unknown>) =>
        Object.assign(mockAnnotationLabelContext, initial),
    useAnnotationLabelContext: () => ({ context: mockAnnotationLabelContext })
}));

vi.mock('#lib/hooks/useGlobalStorage.ts', () => ({
    useGlobalStorage: () => ({
        toggleSampleSelection,
        toggleSampleAnnotationCropSelection: vi.fn(),
        isEditingMode,
        setIsEditingMode: vi.fn(),
        clearReversibleActions: vi.fn(),
        addReversibleAction: vi.fn(),
        reversibleActions: writable([]),
        redoableActions: writable([]),
        undo: vi.fn(),
        redo: vi.fn(),
        lastAnnotationBrushDiameter,
        imageBrightness: writable(0),
        imageContrast: writable(0),
        maskOpacity: writable(0),
        isSampleDetailsSidePanelCollapsed,
        openSampleDetailsSidePanel: vi.fn()
    })
}));

vi.mock('#lib/hooks/useHideAnnotations.ts', () => ({
    useHideAnnotations: () => ({ handleKeyEvent: vi.fn() })
}));

vi.mock('#lib/hooks/useAnnotationSelection/useAnnotationSelection.ts', () => ({
    useAnnotationSelection: () => ({ selectAnnotation: vi.fn() })
}));

vi.mock('#lib/hooks/useAnnotationTarget/useAnnotationTarget.svelte.ts', () => ({
    useAnnotationTarget: vi.fn()
}));

vi.mock('#lib/hooks/useDeleteAnnotationWithUndo/useDeleteAnnotationWithUndo.svelte.ts', () => ({
    useDeleteAnnotationWithUndo: () => ({ deleteWithUndo })
}));

vi.mock('#lib/hooks/useOperatorsDialog/useOperatorsDialog.ts', () => ({
    useOperatorsDialog: () => ({
        openOperatorsDialog: vi.fn(),
        isOperatorsDialogOpen: writable(false)
    })
}));
vi.mock('#lib/hooks/useSettingsDialog/useSettingsDialog.ts', () => ({
    useSettingsDialog: () => ({
        openSettingsDialog: vi.fn(),
        isSettingsDialogOpen: writable(false)
    })
}));
vi.mock('#lib/hooks/useSettings.ts', () => ({
    useSettings: () => ({ settingsStore: writable({ key_toggle_edit_mode: 'e' }) })
}));
vi.mock('#lib/hooks/usePostHog.ts', () => ({
    usePostHog: () => ({ trackEvent: vi.fn() })
}));

vi.mock('#lib/hooks/useAuth/useAuth.ts', () => ({
    default: () => ({ user: userRole ? { role: userRole } : undefined })
}));

vi.mock('$app/navigation', () => ({ afterNavigate: vi.fn(), onNavigate: vi.fn() }));
vi.mock('$app/state', () => ({ page: { data: {}, params: pageParams } }));

vi.mock('#lib/components/index.ts', async () => {
    const stub = (await import('./SampleDetailsPanelStub.test.svelte')).default;
    return {
        Button: stub,
        Card: stub,
        CardContent: stub,
        SampleDetailsSidePanel: (await import('./SidePanelProbe.test.svelte')).default,
        SidePanelToggleButton: stub
    };
});
vi.mock('./SampleDetailsImageContainer/SampleDetailsImageContainer.svelte', async () => ({
    default: (await import('./MaskEditStoreProbe.test.svelte')).default
}));

import SampleDetailsPanel from './SampleDetailsPanel.svelte';
import { probedStore } from './MaskEditStoreProbe.test.svelte';
import { probedSidePanel } from './SidePanelProbe.test.svelte';

const createAnnotationsCache = (annotations: AnnotationView[] = []): AnnotationsCache => ({
    annotations: () => annotations,
    reload: vi.fn(),
    isLoading: () => false,
    onLoaded: () => () => {}
});

const emptySnippet = createRawSnippet(() => ({ render: () => '<div></div>' }));
const defaultProps = {
    sampleId: 'sample-1',
    collectionId: 'collection-1',
    sampleURL: 'http://example.com/image.jpg',
    sample: { width: 100, height: 100, sample_id: 'sample-1' },
    annotationsCache: createAnnotationsCache(),
    refetch: vi.fn(),
    handleEscape,
    breadcrumb: emptySnippet,
    selectableBox: emptySnippet,
    sidePanelItem: emptySnippet
};

describe('SampleDetailsPanel keyboard shortcuts', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mockToolbarContext.status = 'cursor';
        mockToolbarContext.panFrom = undefined;
        mockToolbarContext.brush.size = 100;
        lastAnnotationBrushDiameter.set({});
        mockAnnotationLabelContext.annotationType = null;
        mockAnnotationLabelContext.annotationId = null;
        mockAnnotationLabelContext.isOnAnnotationDetailsView = false;
        mockAnnotationLabelContext.isDrawing = false;
        mockAnnotationLabelContext.isMovingAnnotation = false;
        isEditingMode.set(false);
        userRole = 'labeler';
    });

    it('uses the brush size saved for the collection', () => {
        lastAnnotationBrushDiameter.set({ 'collection-1': 37, 'collection-2': 5 });
        render(SampleDetailsPanel, { props: defaultProps });
        expect(mockToolbarContext.brush.size).toBe(37);
    });

    it('uses the default brush size when nothing is saved for the collection', () => {
        mockToolbarContext.brush.size = 37;
        render(SampleDetailsPanel, { props: defaultProps });
        expect(mockToolbarContext.brush.size).toBe(100);
    });

    it('resets the brush size when switching to a collection with no saved size', async () => {
        lastAnnotationBrushDiameter.set({ 'collection-1': 37 });
        const { rerender } = render(SampleDetailsPanel, { props: defaultProps });
        expect(mockToolbarContext.brush.size).toBe(37);

        await rerender({ ...defaultProps, collectionId: 'collection-2' });
        expect(mockToolbarContext.brush.size).toBe(100);
    });

    it('selects on space and goes back on escape', async () => {
        render(SampleDetailsPanel, { props: defaultProps });
        await fireEvent.keyDown(window, { key: ' ' });
        expect(toggleSampleSelection).toHaveBeenCalledWith('sample-1', 'collection-1');
        await fireEvent.keyDown(window, { key: 'Escape' });
        expect(handleEscape).toHaveBeenCalledOnce();
    });

    it.each(['smart-select', 'find-instances'] as const)(
        'exits %s on escape in editing mode',
        async (status) => {
            isEditingMode.set(true);
            mockToolbarContext.status = status;
            render(SampleDetailsPanel, { props: defaultProps });
            await fireEvent.keyDown(window, { key: 'Escape' });
            expect(mockToolbarContext.status).toBe('cursor');
            expect(handleEscape).not.toHaveBeenCalled();
        }
    );

    it.each([false, true])('ignores fields and dialog buttons with editing=%s', async (editing) => {
        isEditingMode.set(editing);
        const { container } = render(SampleDetailsPanel, { props: defaultProps });
        const targets = document.createElement('div');
        targets.innerHTML = '<input /><div role="dialog"><button>Run</button></div>';
        container.appendChild(targets);
        mockToolbarContext.status = 'bounding-box';
        mockAnnotationLabelContext.annotationType = 'object_detection';
        for (const target of targets.querySelectorAll('input, button')) {
            expect(await fireEvent.keyDown(target, { key: ' ' })).toBe(true);
            await fireEvent.keyUp(target, { key: ' ' });
            await fireEvent.keyDown(target, { key: 'Escape' });
            expect(mockToolbarContext.status).toBe('bounding-box');
            expect(mockAnnotationLabelContext.annotationType).toBe('object_detection');
        }
        expect(toggleSampleSelection).not.toHaveBeenCalled();
        expect(handleEscape).not.toHaveBeenCalled();
    });

    it.each([false, true])('ignores keys on a notice button with editing=%s', async (editing) => {
        isEditingMode.set(editing);
        const notice = createRawSnippet(() => ({ render: () => '<button>Claim</button>' }));
        const { getByRole } = render(SampleDetailsPanel, { props: { ...defaultProps, notice } });
        mockToolbarContext.status = 'bounding-box';
        const button = getByRole('button', { name: 'Claim' });
        expect(await fireEvent.keyDown(button, { key: ' ' })).toBe(true);
        await fireEvent.keyUp(button, { key: ' ' });
        await fireEvent.keyDown(button, { key: 'Escape' });
        expect(toggleSampleSelection).not.toHaveBeenCalled();
        expect(handleEscape).not.toHaveBeenCalled();
        expect(mockToolbarContext.status).toBe('bounding-box');
    });

    it('selects on space when a toolbar button has focus', async () => {
        const { container } = render(SampleDetailsPanel, { props: defaultProps });
        const button = container.appendChild(document.createElement('button'));
        await fireEvent.keyDown(button, { key: ' ' });
        expect(toggleSampleSelection).toHaveBeenCalledWith('sample-1', 'collection-1');
    });

    it('pans on space in editing mode when a toolbar button has focus', async () => {
        isEditingMode.set(true);
        const { container } = render(SampleDetailsPanel, { props: defaultProps });
        const button = container.appendChild(document.createElement('button'));
        mockToolbarContext.status = 'bounding-box';
        await fireEvent.keyDown(button, { key: ' ' });
        expect(mockToolbarContext.status).toBe('drag');
    });

    it.each([false, true])(
        'ignores space on a button that opts out of the shortcut with editing=%s',
        async (editing) => {
            isEditingMode.set(editing);
            const { container } = render(SampleDetailsPanel, { props: defaultProps });
            const button = container.appendChild(document.createElement('button'));
            button.setAttribute('data-ignore-space-shortcut', '');
            mockToolbarContext.status = 'bounding-box';
            expect(await fireEvent.keyDown(button, { key: ' ' })).toBe(true);
            expect(toggleSampleSelection).not.toHaveBeenCalled();
            expect(mockToolbarContext.status).toBe('bounding-box');
        }
    );

    it('restores the active tool when space is released after focus moves to a field', async () => {
        isEditingMode.set(true);
        const { container } = render(SampleDetailsPanel, { props: defaultProps });
        const input = container.appendChild(document.createElement('input'));
        mockToolbarContext.status = 'bounding-box';
        mockAnnotationLabelContext.annotationType = 'object_detection';
        await fireEvent.keyDown(window, { key: ' ' });
        expect(mockToolbarContext.status).toBe('drag');
        await fireEvent.keyUp(input, { key: ' ' });
        expect(mockToolbarContext.status).toBe('bounding-box');
        expect(mockAnnotationLabelContext.annotationType).toBe('object_detection');
    });

    it.each(['polygon', 'bounding-box'])(
        'leaving edit mode resets the %s tool to the cursor',
        (status) => {
            isEditingMode.set(true);
            mockToolbarContext.status = status;
            render(SampleDetailsPanel, { props: defaultProps });

            isEditingMode.set(false);
            flushSync();

            expect(mockToolbarContext.status).toBe('cursor');
        }
    );

    it('leaving edit mode during a Space pan does not restore the tool on Space release', async () => {
        isEditingMode.set(true);
        mockToolbarContext.status = 'polygon';
        render(SampleDetailsPanel, { props: defaultProps });
        await fireEvent.keyDown(window, { key: ' ' });
        expect(mockToolbarContext.status).toBe('drag');

        isEditingMode.set(false);
        flushSync();
        await fireEvent.keyUp(window, { key: ' ' });

        expect(mockToolbarContext.status).toBe('cursor');
        expect(mockToolbarContext.panFrom).toBeUndefined();
    });

    describe('delete shortcut', () => {
        const annotationA1 = {
            sample_id: 'a1',
            parent_sample_id: 'sample-1',
            annotation_collection_id: 'col-1',
            created_at: new Date('2024-01-01T00:00:00Z'),
            annotation_type: 'object_detection' as const,
            annotation_label: { annotation_label_name: 'cat' }
        };

        const renderWithSelectedAnnotation = () => {
            isEditingMode.set(true);
            render(SampleDetailsPanel, {
                props: {
                    ...defaultProps,
                    sample: {
                        ...defaultProps.sample,
                        annotations: [annotationA1]
                    }
                }
            });
            mockAnnotationLabelContext.annotationId = 'a1';
        };

        it('deletes the selected annotation on Delete key', async () => {
            renderWithSelectedAnnotation();

            await fireEvent.keyDown(window, { key: 'Delete' });

            expect(deleteWithUndo).toHaveBeenCalledWith(annotationA1, defaultProps.refetch);
        });

        it('Delete that the edit layer handled does not delete the annotation', async () => {
            renderWithSelectedAnnotation();
            const preventDefault = (event: Event) => event.preventDefault();
            window.addEventListener('keydown', preventDefault, { capture: true });

            await fireEvent.keyDown(window, { key: 'Delete' });
            window.removeEventListener('keydown', preventDefault, { capture: true });

            expect(deleteWithUndo).not.toHaveBeenCalled();
        });

        it('deletes the selected annotation on Backspace key', async () => {
            renderWithSelectedAnnotation();

            await fireEvent.keyDown(window, { key: 'Backspace' });

            expect(deleteWithUndo).toHaveBeenCalledWith(annotationA1, defaultProps.refetch);
        });

        it('does nothing in view mode', async () => {
            mockAnnotationLabelContext.annotationId = 'a1';
            render(SampleDetailsPanel, {
                props: {
                    ...defaultProps,
                    sample: {
                        ...defaultProps.sample,
                        annotations: [annotationA1]
                    }
                }
            });

            await fireEvent.keyDown(window, { key: 'Delete' });

            expect(deleteWithUndo).not.toHaveBeenCalled();
        });

        it('does nothing without labeler role', async () => {
            userRole = 'viewer';
            renderWithSelectedAnnotation();

            await fireEvent.keyDown(window, { key: 'Delete' });

            expect(deleteWithUndo).not.toHaveBeenCalled();
        });

        it('does nothing when no annotation is selected', async () => {
            isEditingMode.set(true);
            mockAnnotationLabelContext.annotationId = null;
            render(SampleDetailsPanel, {
                props: {
                    ...defaultProps,
                    sample: {
                        ...defaultProps.sample,
                        annotations: [annotationA1]
                    }
                }
            });

            await fireEvent.keyDown(window, { key: 'Delete' });

            expect(deleteWithUndo).not.toHaveBeenCalled();
        });

        it('does nothing on Cmd+Backspace', async () => {
            renderWithSelectedAnnotation();

            await fireEvent.keyDown(window, { key: 'Backspace', metaKey: true });

            expect(deleteWithUndo).not.toHaveBeenCalled();
        });

        it('does nothing on a held Delete key', async () => {
            renderWithSelectedAnnotation();

            await fireEvent.keyDown(window, { key: 'Delete', repeat: true });

            expect(deleteWithUndo).not.toHaveBeenCalled();
        });

        it('does nothing when typing in a text input', async () => {
            renderWithSelectedAnnotation();
            const input = document.createElement('input');
            document.body.appendChild(input);

            await fireEvent.keyDown(input, { key: 'Delete' });

            expect(deleteWithUndo).not.toHaveBeenCalled();
            input.remove();
        });

        it('does nothing when an overlay is open', async () => {
            renderWithSelectedAnnotation();
            const dialog = document.createElement('div');
            dialog.setAttribute('role', 'dialog');
            const button = document.createElement('button');
            dialog.appendChild(button);
            document.body.appendChild(dialog);

            await fireEvent.keyDown(button, { key: 'Delete' });

            expect(deleteWithUndo).not.toHaveBeenCalled();
            dialog.remove();
        });

        it.each(['smart-select', 'find-instances', 'label-with-model'])(
            'does nothing when toolbar is in %s state',
            async (status) => {
                mockToolbarContext.status = status;
                renderWithSelectedAnnotation();

                await fireEvent.keyDown(window, { key: 'Delete' });

                expect(deleteWithUndo).not.toHaveBeenCalled();
            }
        );

        it('does nothing on annotation details view', async () => {
            renderWithSelectedAnnotation();
            mockAnnotationLabelContext.isOnAnnotationDetailsView = true;

            await fireEvent.keyDown(window, { key: 'Delete' });

            expect(deleteWithUndo).not.toHaveBeenCalled();
        });

        it.each(['drag', 'polygon', 'bounding-box', 'brush', 'eraser', 'slic'])(
            'deletes in %s toolbar state',
            async (status) => {
                mockToolbarContext.status = status;
                renderWithSelectedAnnotation();

                await fireEvent.keyDown(window, { key: 'Delete' });

                expect(deleteWithUndo).toHaveBeenCalledWith(annotationA1, defaultProps.refetch);
            }
        );

        it('does nothing while an annotation is drawn', async () => {
            mockToolbarContext.status = 'brush';
            renderWithSelectedAnnotation();
            mockAnnotationLabelContext.isDrawing = true;

            await fireEvent.keyDown(window, { key: 'Delete' });

            expect(deleteWithUndo).not.toHaveBeenCalled();
        });

        it('does nothing while an annotation is moved or resized', async () => {
            mockToolbarContext.status = 'bounding-box';
            renderWithSelectedAnnotation();
            mockAnnotationLabelContext.isMovingAnnotation = true;

            await fireEvent.keyDown(window, { key: 'Delete' });

            expect(deleteWithUndo).not.toHaveBeenCalled();
        });

        it.each(['smart-select', 'find-instances', 'label-with-model'])(
            'does nothing while panning from the %s tool',
            async (tool) => {
                mockToolbarContext.status = 'drag';
                mockToolbarContext.panFrom = tool;
                renderWithSelectedAnnotation();

                await fireEvent.keyDown(window, { key: 'Delete' });

                expect(deleteWithUndo).not.toHaveBeenCalled();
            }
        );
    });
});

describe('SampleDetailsPanel annotation locks', () => {
    it('clears the locks when the sample changes in the mounted panel', async () => {
        const { rerender } = render(SampleDetailsPanel, { props: defaultProps });
        mockAnnotationLabelContext.lockedAnnotationIds = new Set(['mask-a1', 'mask-a2']);

        await rerender({
            ...defaultProps,
            sampleId: 'sample-2',
            sample: { width: 100, height: 100, sample_id: 'sample-2' }
        });
        await rerender(defaultProps);

        expect(mockAnnotationLabelContext.lockedAnnotationIds).toEqual(new Set());
    });
});

describe('SampleDetailsPanel notice', () => {
    it('renders the notice between the header and the sample', () => {
        const notice = createRawSnippet(() => ({ render: () => '<p>Notice</p>' }));
        const selectableBox = createRawSnippet(() => ({
            render: () => '<div data-testid="sample-image"></div>'
        }));
        const { getByRole, getByTestId, getByText } = render(SampleDetailsPanel, {
            props: { ...defaultProps, notice, selectableBox }
        });

        const noticeElement = getByText('Notice');
        expect(getByRole('separator').compareDocumentPosition(noticeElement)).toBe(
            Node.DOCUMENT_POSITION_FOLLOWING
        );
        expect(noticeElement.compareDocumentPosition(getByTestId('sample-image'))).toBe(
            Node.DOCUMENT_POSITION_FOLLOWING
        );
    });
});

describe('SampleDetailsPanel mask edit store', () => {
    const maskAnnotation = (sampleId: string): AnnotationView => ({
        sample_id: sampleId,
        parent_sample_id: 'sample-1',
        annotation_collection_id: 'col-1',
        created_at: new Date('2024-01-01T00:00:00Z'),
        annotation_type: 'segmentation_mask',
        annotation_label: { annotation_label_name: 'cat' }
    });
    const nextSampleProps = (cache: AnnotationsCache) => ({
        ...defaultProps,
        sampleId: 'sample-2',
        sample: { width: 50, height: 60, sample_id: 'sample-2' },
        annotationsCache: cache
    });
    const shownStore = (): MaskEditStore => get(probedStore.current!);

    beforeEach(() => {
        vi.clearAllMocks();
        createdStores.length = 0;
        pageParams.dataset_id = 'dataset-1';
        mockAnnotationLabelContext.isOnAnnotationDetailsView = false;
        useReversibleActions().clearReversibleActions();
    });

    it('shares the store of the shown sample by context', () => {
        render(SampleDetailsPanel, { props: defaultProps });

        expect(createdStores).toHaveLength(1);
        expect(shownStore()).toBe(createdStores[0]);
        expect(createdStores[0].params).toMatchObject({
            size: { width: 100, height: 100 },
            parentSampleId: 'sample-1',
            cache: defaultProps.annotationsCache
        });
    });

    it('makes a new store when the cache changes and destroys the old one', async () => {
        const { rerender, unmount } = render(SampleDetailsPanel, { props: defaultProps });
        const nextCache = createAnnotationsCache();

        await rerender(nextSampleProps(nextCache));

        expect(createdStores).toHaveLength(2);
        expect(createdStores[0].destroy).toHaveBeenCalledOnce();
        expect(createdStores[1].destroy).not.toHaveBeenCalled();
        expect(createdStores[1].params).toMatchObject({
            size: { width: 50, height: 60 },
            parentSampleId: 'sample-2',
            cache: nextCache
        });
        expect(shownStore()).toBe(createdStores[1]);

        unmount();
        expect(createdStores[1].destroy).toHaveBeenCalledOnce();
    });

    it('waits for the new store before navigating after the cache changed', async () => {
        const { rerender } = render(SampleDetailsPanel, { props: defaultProps });
        await rerender(nextSampleProps(createAnnotationsCache()));
        let finishSaves = () => {};
        const idle = new Promise<void>((resolve) => (finishSaves = resolve));
        Object.assign(createdStores[1], { isBusy: writable(true), whenIdle: () => idle });
        const [callback] = vi.mocked(onNavigate).mock.calls[0];

        let resolved = false;
        void (callback as () => Promise<void>)().then(() => (resolved = true));
        await Promise.resolve();
        expect(resolved).toBe(false);

        finishSaves();
        await vi.waitFor(() => expect(resolved).toBe(true));
    });

    it('makes a new store for another annotation of the same image on the annotation details page', async () => {
        const detailsProps = (annotationId: string) => ({
            ...defaultProps,
            sampleId: annotationId,
            isOnAnnotationDetailsView: true,
            sample: { ...defaultProps.sample, annotations: [maskAnnotation(annotationId)] },
            annotationsCache: createAnnotationsCache([maskAnnotation(annotationId)])
        });
        const { rerender } = render(SampleDetailsPanel, { props: detailsProps('mask-1') });

        await rerender(detailsProps('mask-2'));

        expect(createdStores).toHaveLength(2);
        expect(createdStores[0].destroy).toHaveBeenCalledOnce();
        expect(createdStores.map((store) => store.params.parentSampleId)).toEqual([
            'sample-1',
            'sample-1'
        ]);
        expect(shownStore()).toBe(createdStores[1]);
    });

    it("keeps the store when the sample's annotations reload", async () => {
        const { rerender } = render(SampleDetailsPanel, { props: defaultProps });

        await rerender({
            ...defaultProps,
            sample: { ...defaultProps.sample, annotations: [maskAnnotation('mask-1')] }
        });

        expect(createdStores).toHaveLength(1);
        expect(createdStores[0].destroy).not.toHaveBeenCalled();
    });

    it('binds each store to the collection and dataset of its sample', async () => {
        const { rerender } = render(SampleDetailsPanel, { props: defaultProps });
        pageParams.dataset_id = 'dataset-2';

        await rerender({
            ...nextSampleProps(createAnnotationsCache()),
            collectionId: 'collection-2'
        });

        expect(forScope.mock.calls).toEqual([
            [{ collectionId: 'collection-1', datasetId: 'dataset-1' }],
            [{ collectionId: 'collection-2', datasetId: 'dataset-2' }]
        ]);
        expect(createdStores.map((store) => store.params.api)).toEqual(
            forScope.mock.results.map((result) => result.value)
        );
    });

    it('drops the undo entries bound to each store that it destroys', async () => {
        const { addReversibleAction, reversibleActions } = useReversibleActions();
        const addEntry = (groupId: string) =>
            addReversibleAction({
                id: `${groupId}-${get(reversibleActions).length}`,
                description: 'Edit annotation',
                execute: vi.fn(),
                timestamp: new Date(),
                groupId
            });
        const undoGroups = () => get(reversibleActions).map((action) => action.groupId);
        const { rerender, unmount } = render(SampleDetailsPanel, { props: defaultProps });
        const addStoreEntries = () =>
            ['mask-edit', 'annotation-delete', 'annotation-move', 'annotation-duplicate'].forEach(
                addEntry
            );
        addStoreEntries();
        addEntry('annotation-edit');

        await rerender(nextSampleProps(createAnnotationsCache()));
        expect(undoGroups()).toEqual(['annotation-edit']);

        addStoreEntries();
        unmount();
        expect(undoGroups()).toEqual(['annotation-edit']);
    });

    it.each([
        { annotations: [], rootRefetches: 1 },
        { annotations: [maskAnnotation('mask-1')], rootRefetches: 0 }
    ])(
        'selects the created annotation when its create returns, with $annotations.length annotations before',
        ({ annotations, rootRefetches }) => {
            render(SampleDetailsPanel, {
                props: { ...defaultProps, annotationsCache: createAnnotationsCache(annotations) }
            });

            createdStores[0].params.onCreated('placeholder-1', {
                ...maskAnnotation('mask-new'),
                annotation_label: { annotation_label_name: 'dog' }
            });

            expect(mockAnnotationLabelContext).toMatchObject({
                annotationId: 'mask-new',
                lastCreatedAnnotationId: 'mask-new',
                annotationType: 'segmentation_mask',
                annotationLabel: 'dog'
            });
            expect(refetchRootCollection).toHaveBeenCalledTimes(rootRefetches);
        }
    );

    it.each([
        { deletedId: 'mask-1', selectedAfter: null },
        { deletedId: 'mask-2', selectedAfter: 'mask-1' }
    ])(
        'sets the selection to $selectedAfter when the store deletes $deletedId',
        async ({ deletedId, selectedAfter }) => {
            const { rerender } = render(SampleDetailsPanel, { props: defaultProps });
            // The store of the next sample must clear the selection too.
            await rerender(nextSampleProps(createAnnotationsCache()));
            mockAnnotationLabelContext.annotationId = 'mask-1';
            const deleted: MaskEdit = {
                kind: 'deleted',
                origin: { kind: 'existing', annotation: maskAnnotation(deletedId) }
            };

            createdStores[1].edits.set(new Map([[deletedId, deleted]]));

            expect(mockAnnotationLabelContext.annotationId).toBe(selectedAfter);
        }
    );
});

describe('SampleDetailsPanel mask edits', () => {
    const cachedMask = {
        sample_id: 'mask-1',
        parent_sample_id: 'sample-1',
        annotation_collection_id: 'col-1',
        created_at: new Date('2024-01-01T00:00:00Z'),
        annotation_type: 'segmentation_mask',
        annotation_label: { annotation_label_name: 'cat' },
        segmentation_details: { x: 0, y: 0, width: 1, height: 1, segmentation_mask: [0, 1, 99] }
    } satisfies AnnotationView;
    const otherMask = { ...cachedMask, sample_id: 'mask-2' };
    // A stroke that the store has not saved yet.
    const stroke: MaskEdit = {
        kind: 'mask',
        pixels: new Uint8Array(100),
        encoded: { rle: [1, 2, 97], boundingBox: { x: 1, y: 0, width: 2, height: 1 } },
        origin: { kind: 'existing', annotation: cachedMask }
    };
    const editedMask = {
        ...cachedMask,
        segmentation_details: { x: 1, y: 0, width: 2, height: 1, segmentation_mask: [1, 2, 97] }
    };
    const findMask = (annotations: AnnotationView[] | undefined) =>
        annotations?.find((annotation) => annotation.sample_id === 'mask-1');

    const renderWithStroke = () => {
        render(SampleDetailsPanel, {
            props: {
                ...defaultProps,
                sidePanelItem: undefined,
                sample: { ...defaultProps.sample, annotations: [cachedMask, otherMask] }
            }
        });
        createdStores[0].edits.set(new Map([['mask-1', stroke]]));
        flushSync();
    };

    beforeEach(() => {
        vi.clearAllMocks();
        createdStores.length = 0;
        mockToolbarContext.status = 'cursor';
        mockAnnotationLabelContext.annotationId = null;
        mockAnnotationLabelContext.isOnAnnotationDetailsView = false;
        mockAnnotationLabelContext.isDrawing = false;
        mockAnnotationLabelContext.isMovingAnnotation = false;
        isEditingMode.set(false);
        userRole = 'labeler';
    });

    it('hands the edited annotations to the image view and the cards', () => {
        renderWithStroke();

        expect(findMask(probedStore.annotations())).toEqual(editedMask);
        expect(findMask(probedSidePanel.annotations())).toEqual(editedMask);
        expect(probedStore.annotations()).toContain(otherMask);
    });

    it('deletes by key with the current mask in its undo entry', async () => {
        isEditingMode.set(true);
        renderWithStroke();
        mockAnnotationLabelContext.annotationId = 'mask-1';

        await fireEvent.keyDown(window, { key: 'Delete' });

        expect(deleteWithUndo).toHaveBeenCalledWith(editedMask, defaultProps.refetch);
    });
});
