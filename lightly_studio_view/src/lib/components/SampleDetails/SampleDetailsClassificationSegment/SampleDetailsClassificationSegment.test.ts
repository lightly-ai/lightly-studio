import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import { render, screen, waitFor } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { toast } from 'svelte-sonner';
import { useEditLock } from '#lib/hooks/useEditLock/useEditLock.ts';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import SampleDetailsClassificationSegment from './SampleDetailsClassificationSegment.svelte';
import { AnnotationClassNotAvailableError } from '#lib/hooks/useCreateLabel/useCreateLabel.ts';
import SampleDetailsSidePanelAnnotation from '#lib/components/SampleDetails/SampleDetailsSidePanel/SampleDetailsSidePanelAnnotation/SampleDetailsSidePanelAnnotation.svelte';
import { TEST_EDIT_LOCK_HOLDER } from '#lib/hooks/useEditLock/editLockHolder.testHelpers.ts';

vi.mock('#lib/hooks/useSaveAnnotationClassColor/useSaveAnnotationClassColor.svelte.ts', () => ({
    useSaveAnnotationClassColor: () => ({ saveClassColor: vi.fn().mockResolvedValue(undefined) })
}));

const mocks = vi.hoisted(() => ({
    collections: [] as { collection_id: string; name: string }[],
    selectedCollectionIds: [] as string[],
    lastCreatedAnnotationId: null as string | null,
    annotationLabels: [] as { annotation_label_id: string; annotation_label_name: string }[],
    deleteAnnotation: vi.fn(),
    createAnnotation: vi.fn(),
    createLabel: vi.fn(),
    updateAnnotations: vi.fn(),
    refetchRootCollection: vi.fn(),
    addReversibleAction: vi.fn(),
    isEditingMode: undefined as unknown as { set: (value: boolean) => void },
    enforceColoringByClassStore: undefined as unknown as { set: (value: boolean) => void },
    userRole: 'labeler' as string | undefined
}));

vi.mock('$app/state', () => ({
    page: { params: { dataset_id: 'dataset-1' }, data: { globalStorage: mocks } }
}));

vi.mock('#lib/hooks/useAnnotation/useAnnotation.ts', () => ({
    useAnnotation: () => ({ annotation: {}, refetch: vi.fn() })
}));

vi.mock('#lib/hooks/useAuth/useAuth.ts', () => ({
    default: () => ({ user: mocks.userRole ? { role: mocks.userRole } : undefined })
}));

// The classification segment imports useAnnotationCollections through the `#lib/hooks/index.ts`
// barrel; mocking the underlying module replaces the barrel re-export too.
vi.mock('#lib/hooks/useAnnotationCollections/useAnnotationCollections.ts', () => ({
    useAnnotationCollections: vi.fn(() => ({ data: mocks.collections, isSuccess: true }))
}));

// Drives the grid-filter seeded collapse: sources missing from the selection start collapsed.
vi.mock('#lib/hooks/useAnnotationCollectionsFilter/useAnnotationCollectionsFilter.ts', async () => {
    const { readable } = await import('svelte/store');
    return {
        useAnnotationCollectionsFilter: vi.fn(() => ({
            isSourceVisible: readable((sourceId: string) =>
                mocks.selectedCollectionIds.includes(sourceId)
            ),
            multipleSourcesVisible: readable(mocks.selectedCollectionIds.length > 1)
        }))
    };
});

vi.mock('#lib/hooks/useGlobalStorage.ts', async () => {
    const { writable } = await import('svelte/store');
    const isEditingMode = writable(false);
    mocks.isEditingMode = isEditingMode;
    return {
        useGlobalStorage: () => ({
            isEditingMode,
            addReversibleAction: mocks.addReversibleAction
        })
    };
});

vi.mock('#lib/hooks/useSettings.ts', async () => {
    const { writable } = await import('svelte/store');
    const enforceColoringByClassStore = writable(false);
    mocks.enforceColoringByClassStore = enforceColoringByClassStore;
    return {
        useSettings: vi.fn(() => ({
            enforceColoringByClassStore
        }))
    };
});

// The component reads annotationLabelContext (annotationSource to tag a new classification's
// source, lastCreatedAnnotationId to keep its group expanded) and sets the last created id on
// create; the real hook throws when rendered without a provider.
vi.mock('#lib/contexts/SampleDetailsAnnotation.svelte.ts', () => ({
    useAnnotationLabelContext: vi.fn(() => ({
        context: {
            annotationSource: null,
            lastCreatedAnnotationId: mocks.lastCreatedAnnotationId
        },
        setLastCreatedAnnotationId: vi.fn()
    }))
}));

vi.mock('#lib/hooks/useAnnotationLabels/useAnnotationLabels.ts', () => ({
    useAnnotationLabels: vi.fn(() => ({ data: mocks.annotationLabels }))
}));

vi.mock('#lib/hooks/useCreateAnnotation/useCreateAnnotation.ts', () => ({
    useCreateAnnotation: vi.fn(() => ({ createAnnotation: mocks.createAnnotation }))
}));

vi.mock('#lib/hooks/useDeleteAnnotation/useDeleteAnnotation.ts', () => ({
    useDeleteAnnotation: vi.fn(() => ({ deleteAnnotation: mocks.deleteAnnotation }))
}));

vi.mock('#lib/hooks/useCreateLabel/useCreateLabel.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/hooks/useCreateLabel/useCreateLabel.ts')>()),
    useCreateLabel: vi.fn(() => ({ createLabel: mocks.createLabel }))
}));

vi.mock('#lib/hooks/useUpdateAnnotationsMutation/useUpdateAnnotationsMutation.ts', () => ({
    useUpdateAnnotationsMutation: vi.fn(() => ({ updateAnnotations: mocks.updateAnnotations }))
}));

vi.mock('#lib/hooks/useCollection/useCollection.ts', () => ({
    useCollectionWithChildren: vi.fn(() => ({ refetch: mocks.refetchRootCollection }))
}));

vi.mock('svelte-sonner', () => ({
    toast: { success: vi.fn(), error: vi.fn() }
}));

vi.mock('#lib/hooks/useCustomLabelColors.ts', async () => {
    const { writable } = await import('svelte/store');
    return {
        useCustomLabelColors: () => ({
            customColorsStore: writable({}),
            customLabelColorsStore: writable({}),
            getCustomColor: () => undefined,
            setCustomColor: vi.fn(),
            hasCustomColor: () => false
        })
    };
});

const groundTruthSource = { collection_id: 'source-gt', name: 'Ground truth' };
const predictionsSource = { collection_id: 'source-pred', name: 'Predictions' };

const createClassification = (
    sampleId: string,
    sourceId: string,
    labelName: string,
    confidence?: number | null
): AnnotationView =>
    ({
        parent_sample_id: 'parent-sample-1',
        sample_id: sampleId,
        annotation_collection_id: sourceId,
        annotation_type: 'classification',
        annotation_label: { annotation_label_name: labelName },
        created_at: new Date('1970-01-01T00:00:00.000Z'),
        confidence
    }) satisfies AnnotationView;

const defaultProps = {
    collectionId: 'collection-1',
    sampleId: 'sample-1',
    annotations: [] as AnnotationView[],
    refetch: vi.fn()
};

const catLabel = { annotation_label_id: 'label-cat', annotation_label_name: 'cat' };
const dogLabel = { annotation_label_id: 'label-dog', annotation_label_name: 'dog' };

describe('SampleDetailsClassificationSegment', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mocks.collections = [];
        mocks.selectedCollectionIds = [];
        mocks.lastCreatedAnnotationId = null;
        mocks.annotationLabels = [];
        mocks.deleteAnnotation.mockReset().mockResolvedValue(undefined);
        mocks.createAnnotation.mockReset().mockResolvedValue({
            sample_id: 'created-1',
            annotation_label: { annotation_label_name: 'cat' }
        });
        mocks.createLabel.mockReset();
        mocks.updateAnnotations.mockReset().mockResolvedValue(undefined);
        mocks.addReversibleAction.mockReset();
        mocks.isEditingMode.set(false);
        mocks.enforceColoringByClassStore.set(false);
        mocks.userRole = 'labeler';
        // The component logs the caught error alongside the toast on every failure path.
        vi.spyOn(console, 'error').mockImplementation(() => {});
    });

    // One saved 'cat' classification, in edit mode.
    const renderEditableRow = (labels = [catLabel]) => {
        const user = userEvent.setup();
        mocks.isEditingMode.set(true);
        mocks.collections = [groundTruthSource];
        mocks.annotationLabels = labels;

        render(SampleDetailsClassificationSegment, {
            props: {
                ...defaultProps,
                annotations: [createClassification('c1', groundTruthSource.collection_id, 'cat')]
            }
        });

        return user;
    };

    // Empty segment in edit mode, with a draft row added and its class dropdown open.
    const openDraftRow = async () => {
        const user = userEvent.setup();
        mocks.isEditingMode.set(true);
        mocks.collections = [groundTruthSource];
        mocks.annotationLabels = [catLabel];

        render(SampleDetailsClassificationSegment, { props: defaultProps });

        await user.click(screen.getByRole('button', { name: 'Add classification' }));
        await user.click(screen.getByTestId('select-list-trigger'));

        return user;
    };

    const deleteButton = () => screen.getByRole('button', { name: 'Delete classification' });

    it.each([false, true])('copies with an existing source: %s', async (existing) => {
        mocks.isEditingMode.set(true);
        mocks.annotationLabels = [catLabel];
        mocks.collections = [groundTruthSource];
        if (existing) mocks.collections.push({ collection_id: 'human', name: 'Human' });
        mocks.createAnnotation.mockRejectedValueOnce(new Error('offline'));
        const onClick = vi.fn();
        const { container } = render(SampleDetailsSidePanelAnnotation, {
            annotation: createClassification('c1', groundTruthSource.collection_id, 'cat'),
            isSelected: false,
            onClick,
            onUpdate: vi.fn(),
            onToggleShowAnnotation: vi.fn(),
            onDeleteAnnotation: vi.fn()
        });
        expect(container.querySelector('button button')).toBeNull();
        screen.getByRole('button', { name: 'Select cat annotation' }).focus();
        await userEvent.keyboard('{Enter} ');
        expect(onClick).toHaveBeenCalledTimes(2);
        onClick.mockClear();
        await userEvent.click(screen.getByLabelText('Duplicate to another annotation source'));
        expect(onClick).not.toHaveBeenCalled();
        const input = screen.getByRole('combobox', { name: 'Annotation source' });
        // A blank name and the annotation's own source offer nothing to pick.
        await userEvent.type(input, ' ');
        expect(screen.queryByRole('option', { name: /Create:/ })).not.toBeInTheDocument();
        await userEvent.type(input, `${groundTruthSource.name}{Enter}`);
        expect(screen.queryByRole('option', { name: /Create:/ })).not.toBeInTheDocument();
        expect(mocks.createAnnotation).not.toHaveBeenCalled();
        await userEvent.clear(input);
        await userEvent.type(input, existing ? 'Human' : ' Human ');
        await userEvent.click(
            screen.getByRole('option', { name: existing ? 'Human' : 'Create: Human' })
        );
        expect(input).toHaveValue(existing ? 'Human' : ' Human ');
        expect(toast.error).toHaveBeenCalled();
        await userEvent.keyboard('{Enter}');
        await waitFor(() =>
            expect(
                screen.queryByRole('combobox', { name: 'Annotation source' })
            ).not.toBeInTheDocument()
        );
        expect(mocks.createAnnotation).toHaveBeenLastCalledWith(
            expect.objectContaining({
                annotation_collection_name: 'Human',
                annotation_label_id: 'label-cat'
            })
        );
    });

    it('renders a flat list without source groups for a single source', () => {
        mocks.collections = [groundTruthSource];
        const annotations = [
            createClassification('c1', groundTruthSource.collection_id, 'bird'),
            createClassification('c2', groundTruthSource.collection_id, 'cat')
        ];

        render(SampleDetailsClassificationSegment, { props: { ...defaultProps, annotations } });

        expect(screen.queryByTestId('annotation-source-group-header')).not.toBeInTheDocument();
        expect(screen.getByText('bird')).toBeInTheDocument();
        expect(screen.getByText('cat')).toBeInTheDocument();
    });

    it('groups classifications under one header per source for multiple sources', () => {
        mocks.collections = [groundTruthSource, predictionsSource];
        mocks.selectedCollectionIds = [
            groundTruthSource.collection_id,
            predictionsSource.collection_id
        ];
        const annotations = [
            createClassification('c1', groundTruthSource.collection_id, 'cat'),
            createClassification('c2', predictionsSource.collection_id, 'zebra'),
            createClassification('c3', groundTruthSource.collection_id, 'dog')
        ];

        render(SampleDetailsClassificationSegment, { props: { ...defaultProps, annotations } });

        const headers = screen.getAllByTestId('annotation-source-group-header');
        expect(headers).toHaveLength(2);
        expect(headers[0]).toHaveTextContent(groundTruthSource.name);
        expect(headers[0]).toHaveTextContent('2');
        expect(headers[1]).toHaveTextContent(predictionsSource.name);
        expect(headers[1]).toHaveTextContent('1');
        expect(screen.getByText('zebra')).toBeInTheDocument();
    });

    it('never shows the visibility eye on classification groups', () => {
        mocks.collections = [groundTruthSource, predictionsSource];
        const annotations = [
            createClassification('c1', groundTruthSource.collection_id, 'cat'),
            createClassification('c2', predictionsSource.collection_id, 'zebra')
        ];

        render(SampleDetailsClassificationSegment, { props: { ...defaultProps, annotations } });

        expect(screen.getAllByTestId('annotation-source-group-header')).toHaveLength(2);
        expect(screen.queryByTestId('source-group-eye')).not.toBeInTheDocument();
        expect(screen.queryByTestId('source-group-eye-off')).not.toBeInTheDocument();
    });

    it('collapses a source left unselected on the grid', () => {
        mocks.collections = [groundTruthSource, predictionsSource];
        mocks.selectedCollectionIds = [groundTruthSource.collection_id];
        const annotations = [
            createClassification('c1', groundTruthSource.collection_id, 'cat'),
            createClassification('c2', predictionsSource.collection_id, 'zebra')
        ];

        render(SampleDetailsClassificationSegment, { props: { ...defaultProps, annotations } });

        // Both headers render, but the unselected Predictions group starts collapsed,
        // hiding its classifications; the selected Ground truth group stays expanded.
        expect(screen.getAllByTestId('annotation-source-group-header')).toHaveLength(2);
        expect(screen.getByText('cat')).toBeInTheDocument();
        expect(screen.queryByText('zebra')).not.toBeInTheDocument();
    });

    it('keeps a freshly created source expanded even though it is unselected', () => {
        // Predictions is unselected on the grid, so it would normally seed collapsed...
        mocks.collections = [groundTruthSource, predictionsSource];
        mocks.selectedCollectionIds = [groundTruthSource.collection_id];
        // ...but the user just created this classification in it, so its group stays open.
        mocks.lastCreatedAnnotationId = 'c2';
        const annotations = [
            createClassification('c1', groundTruthSource.collection_id, 'cat'),
            createClassification('c2', predictionsSource.collection_id, 'zebra')
        ];

        render(SampleDetailsClassificationSegment, { props: { ...defaultProps, annotations } });

        expect(screen.getByText('zebra')).toBeInTheDocument();
    });

    it('expands a collapsed source when its header is clicked', async () => {
        const user = userEvent.setup();
        mocks.collections = [groundTruthSource, predictionsSource];
        mocks.selectedCollectionIds = [groundTruthSource.collection_id];
        const annotations = [
            createClassification('c1', groundTruthSource.collection_id, 'cat'),
            createClassification('c2', predictionsSource.collection_id, 'zebra')
        ];

        render(SampleDetailsClassificationSegment, { props: { ...defaultProps, annotations } });

        expect(screen.queryByText('zebra')).not.toBeInTheDocument();

        await user.click(screen.getByText(predictionsSource.name));

        expect(screen.getByText('zebra')).toBeInTheDocument();
    });

    it.each([0, 0.95])(
        'keeps classification confidence %s when switching modes',
        async (confidence) => {
            mocks.collections = [groundTruthSource];
            mocks.annotationLabels = [catLabel];
            const annotations = [
                createClassification('c1', groundTruthSource.collection_id, 'cat', confidence)
            ];
            render(SampleDetailsClassificationSegment, { props: { ...defaultProps, annotations } });

            expect(screen.getByText(`Confidence: ${confidence}`)).toBeInTheDocument();
            mocks.isEditingMode.set(true);
            expect(await screen.findByRole('combobox')).toHaveTextContent('cat');
            expect(screen.getByText(`Confidence: ${confidence}`)).toBeInTheDocument();
        }
    );

    it.each([0, 0.95])(
        'keeps spatial annotation confidence %s when switching modes',
        async (confidence) => {
            mocks.annotationLabels = [catLabel];
            render(SampleDetailsSidePanelAnnotation, {
                annotation: {
                    ...createClassification(
                        'a1',
                        groundTruthSource.collection_id,
                        'cat',
                        confidence
                    ),
                    annotation_type: 'object_detection'
                },
                isSelected: false,
                onClick: vi.fn(),
                onUpdate: vi.fn(),
                onToggleShowAnnotation: vi.fn(),
                onDeleteAnnotation: vi.fn()
            });

            expect(screen.getByText(`Confidence: ${confidence}`)).toBeInTheDocument();
            mocks.isEditingMode.set(true);
            expect(await screen.findByRole('combobox')).toHaveTextContent('cat');
            expect(screen.getByText(`Confidence: ${confidence}`)).toBeInTheDocument();
        }
    );

    it('does not show confidence line when confidence is null', () => {
        mocks.collections = [groundTruthSource];
        const annotations = [
            createClassification('c1', groundTruthSource.collection_id, 'bird', null)
        ];

        render(SampleDetailsClassificationSegment, { props: { ...defaultProps, annotations } });

        expect(screen.getByText('bird')).toBeInTheDocument();
        expect(screen.queryByText(/Confidence:/)).not.toBeInTheDocument();
    });

    it('keeps source colors when one source starts hidden', () => {
        mocks.collections = [groundTruthSource, predictionsSource];
        mocks.selectedCollectionIds = [groundTruthSource.collection_id];
        mocks.enforceColoringByClassStore.set(false);
        const annotations = [
            createClassification('c1', groundTruthSource.collection_id, 'cat'),
            createClassification('c2', predictionsSource.collection_id, 'zebra')
        ];

        render(SampleDetailsClassificationSegment, { props: { ...defaultProps, annotations } });

        expect(screen.getByTestId(`color-marker-${groundTruthSource.name}`)).toBeInTheDocument();
        expect(screen.getByTestId(`color-marker-${predictionsSource.name}`)).toBeInTheDocument();
    });

    it('hides source group color markers when enforce coloring by class is enabled', () => {
        mocks.collections = [groundTruthSource, predictionsSource];
        mocks.selectedCollectionIds = [
            groundTruthSource.collection_id,
            predictionsSource.collection_id
        ];
        mocks.enforceColoringByClassStore.set(true);
        const annotations = [
            createClassification('c1', groundTruthSource.collection_id, 'cat'),
            createClassification('c2', predictionsSource.collection_id, 'zebra')
        ];

        render(SampleDetailsClassificationSegment, { props: { ...defaultProps, annotations } });

        expect(
            screen.queryByTestId(`color-marker-${groundTruthSource.name}`)
        ).not.toBeInTheDocument();
        expect(
            screen.queryByTestId(`color-marker-${predictionsSource.name}`)
        ).not.toBeInTheDocument();
    });

    it('renders editable rows inside groups with a single add button below', async () => {
        const user = userEvent.setup();
        mocks.isEditingMode.set(true);
        mocks.collections = [groundTruthSource, predictionsSource];
        mocks.selectedCollectionIds = [
            groundTruthSource.collection_id,
            predictionsSource.collection_id
        ];
        const annotations = [
            createClassification('c1', groundTruthSource.collection_id, 'cat'),
            createClassification('c2', predictionsSource.collection_id, 'zebra'),
            createClassification('c3', groundTruthSource.collection_id, 'dog')
        ];

        render(SampleDetailsClassificationSegment, { props: { ...defaultProps, annotations } });

        expect(screen.getAllByTestId('annotation-source-group-header')).toHaveLength(2);
        // One editable combobox per classification, rendered inside the groups.
        expect(screen.getAllByRole('combobox')).toHaveLength(3);
        // The add button is rendered once, below the groups (not duplicated per group).
        expect(screen.getAllByTestId('add-classification-button')).toHaveLength(1);

        // Adding a draft renders an extra editable row without duplicating the add button.
        await user.click(screen.getByTestId('add-classification-button'));
        expect(screen.getAllByRole('combobox')).toHaveLength(4);
        expect(screen.getAllByTestId('add-classification-button')).toHaveLength(1);
    });

    it('names the add button for screen readers instead of leaving it as "+"', () => {
        mocks.isEditingMode.set(true);
        mocks.collections = [groundTruthSource];

        render(SampleDetailsClassificationSegment, { props: defaultProps });

        expect(screen.getByRole('button', { name: 'Add classification' })).toBeInTheDocument();
    });

    describe('deleting a classification', () => {
        it('deletes once and stacks one undo action when clicked twice mid-flight', async () => {
            let resolveDelete = () => {};
            mocks.deleteAnnotation.mockReturnValue(
                new Promise<void>((resolve) => {
                    resolveDelete = resolve;
                })
            );
            const user = renderEditableRow();

            await user.click(deleteButton());
            await user.click(deleteButton());

            expect(mocks.deleteAnnotation).toHaveBeenCalledTimes(1);
            expect(mocks.deleteAnnotation).toHaveBeenCalledWith('c1', 'classification');
            expect(deleteButton()).toBeDisabled();

            resolveDelete();
            await waitFor(() => expect(deleteButton()).not.toBeDisabled());
            expect(mocks.addReversibleAction).toHaveBeenCalledTimes(1);
        });

        it('allows another attempt once a failed delete settles', async () => {
            mocks.deleteAnnotation.mockRejectedValue(new Error('network down'));
            const user = renderEditableRow();

            await user.click(deleteButton());
            await waitFor(() => expect(toast.error).toHaveBeenCalled());
            expect(mocks.addReversibleAction).not.toHaveBeenCalled();
            await user.click(deleteButton());

            expect(mocks.deleteAnnotation).toHaveBeenCalledTimes(2);
        });
    });

    describe('creating a classification', () => {
        it('creates the annotation and drops the draft row when an existing class is picked', async () => {
            const user = await openDraftRow();

            await user.click(screen.getByRole('option', { name: 'cat' }));

            await waitFor(() =>
                expect(mocks.createAnnotation).toHaveBeenCalledWith({
                    parent_sample_id: 'sample-1',
                    annotation_type: 'classification',
                    annotation_label_id: 'label-cat',
                    annotation_collection_name: undefined
                })
            );
            // The sample had no classifications, so the root collection counts need a refresh.
            expect(mocks.refetchRootCollection).toHaveBeenCalled();
            expect(mocks.addReversibleAction).toHaveBeenCalledTimes(1);
            await waitFor(() => expect(screen.queryByRole('combobox')).not.toBeInTheDocument());
        });

        it('creates the class first when the typed name is new', async () => {
            mocks.userRole = 'editor';
            mocks.createLabel.mockResolvedValue({
                annotation_label_id: 'label-otter',
                annotation_label_name: 'otter'
            });
            const user = await openDraftRow();

            await user.type(screen.getByTestId('select-list-input'), 'otter{Enter}');

            await waitFor(() =>
                expect(mocks.createLabel).toHaveBeenCalledWith({
                    dataset_id: 'dataset-1',
                    annotation_label_name: 'otter'
                })
            );
            expect(mocks.createAnnotation).toHaveBeenCalledWith(
                expect.objectContaining({ annotation_label_id: 'label-otter' })
            );
        });

        it('shows the class error when the class cannot be created', async () => {
            mocks.userRole = 'editor';
            mocks.createLabel.mockRejectedValue(new AnnotationClassNotAvailableError('zebra'));
            const user = await openDraftRow();

            await user.type(screen.getByTestId('select-list-input'), 'zebra{Enter}');

            await waitFor(() => expect(toast.error).toHaveBeenCalled());
            expect(mocks.createLabel).toHaveBeenCalled();
            expect(mocks.createAnnotation).not.toHaveBeenCalled();
            expect(toast.error).toHaveBeenCalledTimes(1);
            expect(toast.error).toHaveBeenCalledWith(
                'Class "zebra" is no longer available. Choose another class.'
            );
        });

        it('drops the draft row when its trash button is clicked', async () => {
            const user = await openDraftRow();

            await user.click(screen.getByRole('button', { name: 'Remove classification draft' }));

            expect(screen.queryByRole('combobox')).not.toBeInTheDocument();
            expect(mocks.createAnnotation).not.toHaveBeenCalled();
        });

        it('keeps the draft row when the create fails', async () => {
            mocks.createAnnotation.mockRejectedValue(new Error('network down'));
            const user = await openDraftRow();

            await user.click(screen.getByRole('option', { name: 'cat' }));

            await waitFor(() => expect(toast.error).toHaveBeenCalled());
            expect(screen.getByRole('combobox')).toBeInTheDocument();
        });
    });

    describe('changing a classification label', () => {
        it('shows the current class on the trigger and updates on selection', async () => {
            const user = renderEditableRow([catLabel, dogLabel]);

            expect(screen.getByTestId('select-list-trigger')).toHaveTextContent('cat');

            await user.click(screen.getByTestId('select-list-trigger'));
            await user.click(screen.getByRole('option', { name: 'dog' }));

            await waitFor(() =>
                expect(mocks.updateAnnotations).toHaveBeenCalledWith([
                    {
                        annotation_id: 'c1',
                        collection_id: 'collection-1',
                        label_name: 'dog'
                    }
                ])
            );
            await waitFor(() => expect(mocks.addReversibleAction).toHaveBeenCalledTimes(1));
        });

        it('reports an error when the update fails', async () => {
            mocks.updateAnnotations.mockRejectedValue(new Error('network down'));
            const user = renderEditableRow([catLabel, dogLabel]);

            await user.click(screen.getByTestId('select-list-trigger'));
            await user.click(screen.getByRole('option', { name: 'dog' }));

            await waitFor(() => expect(toast.error).toHaveBeenCalled());
            expect(mocks.addReversibleAction).not.toHaveBeenCalled();
        });
    });

    describe('empty state copy', () => {
        it('shows edit guidance for users who can edit when there are no classifications', () => {
            mocks.userRole = 'labeler';
            render(SampleDetailsClassificationSegment, { props: defaultProps });

            expect(screen.getByTestId('empty-state-message')).toHaveTextContent(
                'No classifications. Click Edit annotations to add one.'
            );
        });

        it('shows plain "No classifications." without edit guidance for viewer role', () => {
            mocks.userRole = 'viewer';
            render(SampleDetailsClassificationSegment, { props: defaultProps });

            expect(screen.getByTestId('empty-state-message')).toHaveTextContent(
                'No classifications.'
            );
        });

        it('shows plain "No classifications." while the edit lock is not open', () => {
            useEditLock().setEditLock('locked', TEST_EDIT_LOCK_HOLDER);
            render(SampleDetailsClassificationSegment, { props: defaultProps });

            expect(screen.getByTestId('empty-state-message')).toHaveTextContent(
                /^No classifications\.$/
            );
        });

        afterEach(() => {
            useEditLock().setEditLock('open', TEST_EDIT_LOCK_HOLDER);
        });
    });
});
