import { render, screen, waitFor } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import TriggerEvaluationDialog from './TriggerEvaluationDialog.svelte';

let annotationCollectionsData: {
    collection_id: string;
    name: string;
    annotation_types: string[];
}[] = [];

vi.mock('$lib/hooks/useAnnotationCollections/useAnnotationCollections', () => ({
    useAnnotationCollections: () => ({ data: annotationCollectionsData })
}));

vi.mock('$lib/hooks', async (importOriginal) => {
    const { readable } = await import('svelte/store');
    return {
        ...(await importOriginal<object>()),
        useTags: () => ({ tags: readable([{ tag_id: 'tag-test', name: 'test' }]) })
    };
});

const triggerMock = vi.fn();
let isPending = false;

vi.mock('./useTriggerEvaluation.svelte', () => ({
    useTriggerEvaluation: () => ({
        mutation: {
            get isPending() {
                return isPending;
            }
        },
        trigger: triggerMock
    })
}));

const defaultProps = {
    datasetId: 'dataset-1',
    collectionId: 'collection-1',
    open: true,
    onOpenChange: vi.fn()
};

const pickOption = async (
    user: ReturnType<typeof userEvent.setup>,
    selectTestId: string,
    optionName: string
) => {
    await user.click(screen.getByTestId(selectTestId));
    await user.click(await waitFor(() => screen.getByRole('option', { name: optionName })));
};

describe('TriggerEvaluationDialog', () => {
    beforeAll(() => {
        Element.prototype.scrollIntoView = vi.fn();
        Element.prototype.hasPointerCapture = vi.fn(() => false);
        Element.prototype.setPointerCapture = vi.fn();
        Element.prototype.releasePointerCapture = vi.fn();
    });

    beforeEach(() => {
        annotationCollectionsData = [
            { collection_id: 'a', name: 'gt', annotation_types: ['object_detection'] },
            { collection_id: 'b', name: 'pred', annotation_types: ['object_detection'] }
        ];
        triggerMock.mockReset();
        isPending = false;
    });

    it('renders the form with task and source selections', () => {
        render(TriggerEvaluationDialog, { props: defaultProps });

        expect(
            screen.getByText(
                'Find mistakes by comparing predictions with your reference annotations.'
            )
        ).toBeInTheDocument();
        expect(screen.getByTestId('evaluation-type-select')).toBeInTheDocument();
        expect(screen.getByTestId('gt-source-select')).toBeInTheDocument();
        expect(screen.getByTestId('pred-source-select')).toBeInTheDocument();
        expect(screen.getByRole('heading', { name: 'New evaluation' })).toBeInTheDocument();
        expect(screen.getByText('Task to evaluate')).toBeInTheDocument();
        expect(screen.queryByTestId('evaluation-duration-note')).not.toBeInTheDocument();

        // Editable name, empty by default with the auto-name shown as placeholder.
        const nameInput = screen.getByTestId('evaluation-name-input') as HTMLInputElement;
        expect(nameInput).toHaveValue('');
        expect(nameInput.placeholder).toMatch(/^object_detection \d{4}-\d{2}-\d{2}/);
    });

    it('shows object-detection config fields by default', () => {
        render(TriggerEvaluationDialog, { props: defaultProps });

        expect(screen.getByTestId('iou-threshold-slider')).toBeInTheDocument();
        expect(screen.getByTestId('classwise-switch')).toBeInTheDocument();
    });

    it('disables the submit button until distinct sources are selected', () => {
        render(TriggerEvaluationDialog, { props: defaultProps });

        expect(screen.getByTestId('trigger-evaluation-submit')).toBeDisabled();
    });

    it('shows an empty state and hides source selects when no source matches the eval type', () => {
        annotationCollectionsData = [
            { collection_id: 'a', name: 'gt', annotation_types: ['classification'] }
        ];
        render(TriggerEvaluationDialog, { props: defaultProps });

        // Default eval type is object_detection; the only source is classification.
        expect(screen.getByTestId('no-matching-sources-warning')).toBeInTheDocument();
        expect(screen.queryByTestId('gt-source-select')).not.toBeInTheDocument();
        expect(screen.getByTestId('trigger-evaluation-submit')).toBeDisabled();
    });

    it('sends the matching settings of an instance segmentation run', async () => {
        annotationCollectionsData = [
            { collection_id: 'a', name: 'gt', annotation_types: ['segmentation_mask'] },
            { collection_id: 'b', name: 'pred', annotation_types: ['segmentation_mask'] }
        ];
        const user = userEvent.setup();
        render(TriggerEvaluationDialog, { props: defaultProps });

        await pickOption(user, 'evaluation-type-select', 'Instance Segmentation');
        await pickOption(user, 'gt-source-select', 'gt');
        await pickOption(user, 'pred-source-select', 'pred');
        expect(screen.getByTestId('iou-threshold-slider')).toBeInTheDocument();
        expect(screen.getByTestId('classwise-switch')).toBeInTheDocument();
        await user.click(screen.getByTestId('trigger-evaluation-submit'));

        expect(triggerMock).toHaveBeenCalledWith(
            expect.objectContaining({
                task_type: 'instance_segmentation',
                config: { iou_threshold: 0.5, classwise: true }
            })
        );
        expect(triggerMock.mock.calls[0][0]).not.toHaveProperty('filter');
    });

    it('evaluates only the images of the selected tag', async () => {
        const user = userEvent.setup();
        render(TriggerEvaluationDialog, { props: defaultProps });

        await pickOption(user, 'gt-source-select', 'gt');
        await pickOption(user, 'pred-source-select', 'pred');
        await pickOption(user, 'evaluation-tag-select', 'test');
        await user.click(screen.getByTestId('trigger-evaluation-submit'));

        expect(triggerMock).toHaveBeenCalledWith(
            expect.objectContaining({ filter: { sample_filter: { tag_ids: ['tag-test'] } } })
        );
    });
});
