import { fireEvent, render, screen, waitFor, within } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { createRawSnippet, type ComponentProps } from 'svelte';
import { get } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { page } from '$app/state';
import type { AnnotationView, TagTable } from '#lib/api/lightly_studio_local/index.ts';
import {
    deleteAnnotation,
    removeTagFromSample,
    updateAnnotations
} from '#lib/api/lightly_studio_local/sdk.gen.ts';
import {
    createAnnotationLabelContext,
    type AnnotationLabelContext
} from '#lib/contexts/SampleDetailsAnnotation.svelte.ts';
import { createSampleDetailsToolbarContext } from '#lib/contexts/SampleDetailsToolbar.svelte.ts';
import { useGlobalStorage } from '#lib/hooks/index.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import SampleDetailsSidePanel from './SampleDetailsSidePanel.svelte';

vi.mock('$app/state', () => import('#lib/testing/mockPage.test.svelte'));
vi.mock('#lib/hooks/usePostHog.ts', () => ({
    usePostHog: () => ({ trackEvent: vi.fn() })
}));
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    readAnnotationLabels: vi.fn(async () => ({
        data: [
            { annotation_label_id: 'label-cat', annotation_label_name: 'cat' },
            { annotation_label_id: 'label-dog', annotation_label_name: 'dog' }
        ]
    })),
    readAnnotationCollections: vi.fn(async () => ({
        data: [{ collection_id: 'source-1', name: 'Ground truth' }]
    })),
    readCollectionHierarchy: vi.fn(async () => ({ data: [] })),
    removeTagFromSample: vi.fn(async () => ({ data: true })),
    updateAnnotations: vi.fn(async () => ({ data: [] })),
    deleteAnnotation: vi.fn(async () => ({ data: { status: 'deleted' } }))
}));

const catBox: AnnotationView = {
    sample_id: 'cat-box',
    parent_sample_id: 'sample-1',
    annotation_collection_id: 'source-1',
    annotation_type: 'object_detection',
    annotation_label: { annotation_label_name: 'cat' },
    object_detection_details: { x: 0, y: 0, width: 10, height: 10 },
    created_at: new Date('2026-01-01')
};
const birdMask: AnnotationView = {
    ...catBox,
    sample_id: 'bird-mask',
    annotation_type: 'segmentation_mask',
    annotation_label: { annotation_label_name: 'bird' },
    object_detection_details: undefined
};

const tags: TagTable[] = [{ tag_id: 'tag-1', name: 'night', collection_id: 'collection-1' }];

const onUpdate = vi.fn();
const defaultProps: ComponentProps<typeof SampleDetailsSidePanel> = {
    sample: { sample_id: 'sample-1', annotations: [catBox, birdMask] },
    onUpdate,
    annotationsIdsToHide: new Set<string>(),
    collectionId: 'collection-1',
    isPanModeEnabled: false
};

const renderPanel = (
    props: Partial<typeof defaultProps> = {},
    initialContext: AnnotationLabelContext = {}
) => {
    let context: AnnotationLabelContext = {};
    render(QueryHarness, {
        setup: () => {
            context = createAnnotationLabelContext(initialContext);
            createSampleDetailsToolbarContext();
        },
        component: SampleDetailsSidePanel as never,
        childProps: { ...defaultProps, ...props }
    });
    return context;
};

const getSelectButton = (className: string) =>
    screen.getByRole('button', { name: `Select ${className} annotation` });
const getRow = (className: string) => getSelectButton(className).parentElement!;
/** Finds an action by its tooltip, because the icons of a row have no accessible name. */
const findRowAction = async (className: string, tooltip: RegExp) => {
    for (const trigger of within(getRow(className)).getAllByRole('button')) {
        await fireEvent.mouseEnter(trigger);
        const isMatch = tooltip.test(screen.queryByRole('tooltip')?.textContent.trim() ?? '');
        await fireEvent.mouseLeave(trigger);
        await waitFor(() => expect(screen.queryByRole('tooltip')).not.toBeInTheDocument());
        // The icon handles the click, not the tooltip trigger around it.
        if (isMatch) return trigger.querySelector('svg')!;
    }
    throw new Error(`No action with tooltip ${tooltip} in the ${className} row`);
};
const getClassPicker = (className: string) =>
    within(getRow(className)).getByTestId('select-list-trigger');
const pickClass = async (from: string, to: string) => {
    const user = userEvent.setup();
    await user.click(getClassPicker(from));
    await user.click(await screen.findByRole('option', { name: to }));
};

/** Waits for the classes and the sources, because most row actions need them. */
const renderLoadedPanel = async (...args: Parameters<typeof renderPanel>) => {
    const context = renderPanel(...args);
    await waitFor(() => {
        expect(getClassPicker('cat')).toHaveTextContent('cat');
        expect(
            within(getRow('cat')).getByLabelText('Duplicate to another annotation source')
        ).toBeEnabled();
    });
    return context;
};

describe('SampleDetailsSidePanel', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        const globalStorage = useGlobalStorage();
        globalStorage.setIsEditingMode(true);
        globalStorage.clearReversibleActions();
        page.params = { dataset_id: 'dataset-1', collection_id: 'collection-1' };
        page.data = { globalStorage } as unknown as typeof page.data;
    });

    it('shows the header, tags, captions and metadata of the sample', () => {
        const createTextSnippet = (text: string) =>
            createRawSnippet(() => ({ render: () => `<span>${text}</span>` }));
        renderPanel({
            sample: {
                sample_id: 'sample-1',
                tags,
                captions: [
                    {
                        sample_id: 'caption-1',
                        parent_sample_id: 'sample-1',
                        text: 'A cat at night'
                    }
                ]
            },
            header: createTextSnippet('Panel header'),
            metadataItem: createTextSnippet('Panel metadata')
        });

        const header = screen.getByText('Panel header');
        const tag = screen.getByText('night');
        expect(header.compareDocumentPosition(tag)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
        expect(screen.getByDisplayValue('A cat at night')).toBeInTheDocument();
        expect(screen.getByText('Panel metadata')).toBeInTheDocument();
    });

    it('reloads the sample after a tag is removed', async () => {
        renderPanel({ sample: { sample_id: 'sample-1', tags } });

        await fireEvent.click(screen.getByRole('button', { name: 'Remove tag night' }));

        await waitFor(() => expect(onUpdate).toHaveBeenCalledOnce());
        expect(removeTagFromSample).toHaveBeenCalledExactlyOnceWith(
            expect.objectContaining({
                path: { collection_id: 'collection-1', sample_id: 'sample-1', tag_id: 'tag-1' }
            })
        );
    });

    describe('selecting an annotation', () => {
        it('selects a row, scrolls to it and deselects it with a second click', async () => {
            const context = await renderLoadedPanel();
            const scrollIntoView = vi.mocked(Element.prototype.scrollIntoView);

            await fireEvent.click(getSelectButton('cat'));

            expect(context.annotationId).toBe('cat-box');
            await waitFor(() =>
                expect(scrollIntoView.mock.contexts).toContain(getSelectButton('cat'))
            );

            await fireEvent.click(getSelectButton('cat'));

            expect(context.annotationId).toBeNull();
        });

        it('does not select a row during a pan', async () => {
            const context = await renderLoadedPanel({ isPanModeEnabled: true });

            await fireEvent.click(getSelectButton('cat'));

            expect(context.annotationId).toBeUndefined();
        });

        it('scrolls to the annotation that was just created', async () => {
            await renderLoadedPanel({}, { lastCreatedAnnotationId: 'bird-mask' });

            await waitFor(() =>
                expect(vi.mocked(Element.prototype.scrollIntoView).mock.contexts).toContain(
                    getSelectButton('bird')
                )
            );
        });
    });

    it('hides and shows one annotation', async () => {
        await renderLoadedPanel();

        await fireEvent.click(await findRowAction('cat', /^Hide annotation/));

        expect(await findRowAction('cat', /^Show annotation/)).toBeInTheDocument();
        expect(await findRowAction('bird', /^Hide annotation/)).toBeInTheDocument();

        await fireEvent.click(await findRowAction('cat', /^Show annotation/));

        expect(await findRowAction('cat', /^Hide annotation/)).toBeInTheDocument();
    });

    it('locks and unlocks a mask without selecting it', async () => {
        const context = await renderLoadedPanel();

        await fireEvent.click(await findRowAction('bird', /^Lock annotation/));

        expect(context.lockedAnnotationIds).toEqual(new Set(['bird-mask']));

        await fireEvent.click(await findRowAction('bird', /^Unlock annotation/));

        expect(context.lockedAnnotationIds).toEqual(new Set());
        expect(context.annotationId).toBeUndefined();
    });

    it('deletes the selected annotation and clears the selection', async () => {
        const context = await renderLoadedPanel({}, { annotationId: 'cat-box' });

        await fireEvent.click(await findRowAction('cat', /^Delete annotation/));

        await waitFor(() => expect(onUpdate).toHaveBeenCalledOnce());
        expect(deleteAnnotation).toHaveBeenCalledExactlyOnceWith(
            expect.objectContaining({
                path: { collection_id: 'collection-1', annotation_id: 'cat-box' }
            })
        );
        await waitFor(() => expect(context.annotationId).toBeNull());
        expect(get(useGlobalStorage().reversibleActions)).toHaveLength(1);
    });

    describe('changing the class', () => {
        it('saves the class, reloads the sample and uses the class for new annotations', async () => {
            const context = await renderLoadedPanel();

            await pickClass('cat', 'dog');

            await waitFor(() => expect(context.annotationLabel).toBe('dog'));
            expect(updateAnnotations).toHaveBeenCalledExactlyOnceWith(
                expect.objectContaining({
                    path: { collection_id: 'collection-1' },
                    body: [
                        {
                            annotation_id: 'cat-box',
                            collection_id: 'collection-1',
                            label_name: 'dog'
                        }
                    ]
                })
            );
            expect(onUpdate).toHaveBeenCalled();
            expect(get(useGlobalStorage().lastAnnotationLabel)['collection-1']).toBe('dog');
        });

        it('sends the previous class when the change is undone', async () => {
            const context = await renderLoadedPanel();
            await pickClass('cat', 'dog');
            await waitFor(() => expect(context.annotationLabel).toBe('dog'));
            onUpdate.mockClear();

            await useGlobalStorage().undo();

            expect(updateAnnotations).toHaveBeenLastCalledWith(
                expect.objectContaining({
                    body: [expect.objectContaining({ annotation_id: 'cat-box', label_name: 'cat' })]
                })
            );
            expect(onUpdate).toHaveBeenCalledOnce();
        });

        it('keeps a mask selected, so the mask tool continues on it', async () => {
            // Opening the class picker deselects a selected mask, so the change must restore it.
            const context = await renderLoadedPanel({}, { annotationId: 'bird-mask' });

            await pickClass('bird', 'dog');

            await waitFor(() => expect(context.annotationLabel).toBe('dog'));
            expect(context.annotationId).toBe('bird-mask');
        });
    });
});
