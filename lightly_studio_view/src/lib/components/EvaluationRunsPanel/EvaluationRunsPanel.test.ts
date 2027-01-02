import { fireEvent, render, screen } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { EvaluationRunView } from '#lib/api/lightly_studio_local/types.gen.ts';
import EvaluationRunsPanel from './EvaluationRunsPanel.svelte';

vi.mock(
    './EvaluationRunItem/EvaluationRunConfusionMatrixSection/EvaluationRunConfusionMatrixSection.svelte',
    async () => {
        const module =
            await import('./EvaluationRunItem/EvaluationRunConfusionMatrixSection/EvaluationRunConfusionMatrixSectionMock.test.svelte');
        return { default: module.default };
    }
);

vi.mock('./TriggerEvaluationDialog/TriggerEvaluationDialog.svelte', async () => {
    const module =
        await import('./TriggerEvaluationDialog/TriggerEvaluationDialogMock.test.svelte');
    return { default: module.default };
});

vi.mock('#lib/hooks/useRecomputeEvaluationRun/useRecomputeEvaluationRun.svelte.ts', () => ({
    useRecomputeEvaluationRun: () => ({
        mutation: { isPending: false },
        recompute: vi.fn()
    })
}));

vi.mock('./DeleteEvaluationRun/useDeleteEvaluationRun.svelte', () => ({
    useDeleteEvaluationRun: () => ({ mutation: { isPending: false }, remove: vi.fn() })
}));

const { trackEvent } = vi.hoisted(() => ({ trackEvent: vi.fn() }));
vi.mock('#lib/hooks/index.ts', async (importOriginal) => ({
    ...((await importOriginal()) as object),
    usePostHog: () => ({ trackEvent })
}));

const auth = vi.hoisted(() => ({ role: undefined as string | undefined }));
vi.mock('#lib/hooks/useAuth/useAuth.ts', () => ({
    default: () => ({
        user: auth.role ? { role: auth.role, email: `${auth.role}@example.com` } : undefined,
        isAuthenticated: !!auth.role
    })
}));

const noop = () => {};

const makeRun = (
    overrides: Partial<EvaluationRunView> & Pick<EvaluationRunView, 'id' | 'name'>
): EvaluationRunView => ({
    task_type: 'object_detection',
    evaluation_run_configuration: {},
    created_at: new Date('2026-01-01T00:00:00Z'),
    stale_since: null,
    gt_annotation_source: 'gt_v1',
    pred_annotation_source: 'pred_v1',
    ...overrides
});

type Props = {
    onClose: () => void;
    evaluationRuns: EvaluationRunView[];
    isLoading: boolean;
    error?: string;
    datasetId?: string;
    collectionId?: string;
    onCompare?: (runIds: string[]) => void;
};

const renderPanel = (overrides: Partial<Props> = {}) =>
    render(EvaluationRunsPanel, {
        props: {
            onClose: noop,
            evaluationRuns: [],
            isLoading: false,
            ...overrides
        }
    });

describe('EvaluationRunsPanel', () => {
    beforeEach(() => {
        auth.role = undefined;
    });

    it('renders a spinner while loading', () => {
        const { container } = renderPanel({ isLoading: true });

        expect(container.querySelector('.animate-spin')).toBeInTheDocument();
        expect(screen.queryByTestId('evaluation-runs-list')).not.toBeInTheDocument();
        expect(screen.queryByTestId('evaluation-runs-empty')).not.toBeInTheDocument();
    });

    it('renders an error message when error is set', () => {
        renderPanel({ error: 'boom' });

        expect(screen.getByText(/Error loading evaluations: boom/)).toBeInTheDocument();
    });

    it('renders the empty state when there are no runs', () => {
        renderPanel({ evaluationRuns: [] });

        expect(screen.getByTestId('evaluation-runs-empty')).toBeInTheDocument();
        expect(screen.getByText('No evaluations yet')).toBeInTheDocument();
        expect(screen.queryByTestId('evaluation-runs-list')).not.toBeInTheDocument();
    });

    it('renders one item per run', () => {
        const runs: EvaluationRunView[] = [
            makeRun({ id: 'run-a', name: 'Run A' }),
            makeRun({ id: 'run-b', name: 'Run B' })
        ];
        renderPanel({ evaluationRuns: runs });

        expect(screen.getByTestId('evaluation-run-item-Run A')).toBeInTheDocument();
        expect(screen.getByTestId('evaluation-run-item-Run B')).toBeInTheDocument();
        expect(screen.getByText('Run A')).toBeInTheDocument();
        expect(screen.getByText('Run B')).toBeInTheDocument();
    });

    it('shows only the expanded run and collapses it on a second click', async () => {
        const runs: EvaluationRunView[] = [
            makeRun({
                id: 'run-a',
                name: 'Run A',
                evaluation_run_configuration: { iou_threshold: 0.5 }
            }),
            makeRun({
                id: 'run-b',
                name: 'Run B',
                evaluation_run_configuration: { iou_threshold: 0.75 }
            })
        ];
        renderPanel({ evaluationRuns: runs });

        const itemA = screen.getByTestId('evaluation-run-item-Run A');

        await fireEvent.click(itemA);
        expect(screen.getByTestId('evaluation-run-item-Run A')).toHaveAttribute(
            'aria-expanded',
            'true'
        );
        expect(screen.getAllByTestId('evaluation-run-details')).toHaveLength(1);
        expect(screen.queryByText('Run B')).not.toBeInTheDocument();

        await fireEvent.click(screen.getByTestId('evaluation-run-item-Run A'));
        expect(screen.queryByTestId('evaluation-run-details')).not.toBeInTheDocument();
        expect(screen.getByTestId('evaluation-run-item-Run A')).toBeInTheDocument();
        expect(screen.getByTestId('evaluation-run-item-Run B')).toBeInTheDocument();
        expect(screen.getByText('Run B')).toBeInTheDocument();
    });

    it('renders a back button when a run is expanded and collapses on click', async () => {
        const runs: EvaluationRunView[] = [
            makeRun({ id: 'run-a', name: 'Run A' }),
            makeRun({ id: 'run-b', name: 'Run B' })
        ];
        renderPanel({ evaluationRuns: runs });

        expect(screen.queryByTestId('evaluation-runs-back-button')).not.toBeInTheDocument();

        await fireEvent.click(screen.getByTestId('evaluation-run-item-Run A'));
        const backButton = screen.getByTestId('evaluation-runs-back-button');
        expect(backButton).toBeInTheDocument();

        await fireEvent.click(backButton);
        expect(screen.queryByTestId('evaluation-runs-back-button')).not.toBeInTheDocument();
        expect(screen.getByTestId('evaluation-run-item-Run A')).toBeInTheDocument();
        expect(screen.getByTestId('evaluation-run-item-Run B')).toBeInTheDocument();
        expect(screen.queryByTestId('evaluation-run-details')).not.toBeInTheDocument();
    });

    it('invokes onClose when the close button is clicked', async () => {
        const onClose = vi.fn();
        renderPanel({ onClose });

        await fireEvent.click(screen.getByTestId('evaluation-runs-close-button'));
        expect(onClose).toHaveBeenCalledTimes(1);
    });

    it('hides the add button when datasetId or collectionId is missing', () => {
        renderPanel();

        expect(screen.queryByTestId('evaluation-runs-add-button')).not.toBeInTheDocument();
    });

    it('shows the add button and opens the trigger dialog when ids are provided', async () => {
        renderPanel({ datasetId: 'dataset-1', collectionId: 'collection-1' });

        const addButton = screen.getByRole('button', { name: 'New evaluation' });
        expect(addButton).toBeInTheDocument();

        await fireEvent.click(addButton);
        expect(screen.getByTestId('trigger-evaluation-dialog-mock')).toBeInTheDocument();
    });

    it.each([
        ['viewer', false],
        ['labeler', false],
        ['editor', true]
    ])('shows the add button for %s: %s', (role, shown) => {
        auth.role = role;
        renderPanel({ datasetId: 'dataset-1', collectionId: 'collection-1' });

        expect(screen.queryByTestId('evaluation-runs-add-button') !== null).toBe(shown);
    });
});

describe('EvaluationRunsPanel comparison', () => {
    const compareProps = {
        datasetId: 'dataset-1',
        collectionId: 'collection-1',
        onCompare: vi.fn()
    };

    it('shows the compare button to a viewer, who cannot add runs', () => {
        auth.role = 'viewer';
        renderPanel(compareProps);

        expect(screen.queryByTestId('evaluation-runs-add-button')).not.toBeInTheDocument();
        expect(screen.getByTestId('compare-evaluation-runs-button')).toBeInTheDocument();
    });

    it('hides the compare checkbox for semantic segmentation runs', () => {
        renderPanel({
            ...compareProps,
            evaluationRuns: [
                makeRun({ id: 'run-1', name: 'detection' }),
                makeRun({ id: 'run-2', name: 'semantic', task_type: 'semantic_segmentation' })
            ]
        });

        expect(screen.getAllByTestId('evaluation-run-compare-checkbox')).toHaveLength(1);
    });

    it('compares the ticked runs in list order', async () => {
        const onCompare = vi.fn();
        renderPanel({
            ...compareProps,
            onCompare,
            evaluationRuns: [
                makeRun({ id: 'run-1', name: 'first' }),
                makeRun({ id: 'run-2', name: 'second' })
            ]
        });
        const [firstCheckbox, secondCheckbox] = screen.getAllByTestId(
            'evaluation-run-compare-checkbox'
        );
        const compareButton = screen.getByTestId('compare-evaluation-runs-button');
        expect(compareButton).toBeDisabled();

        await fireEvent.click(secondCheckbox);
        await fireEvent.click(firstCheckbox);
        expect(compareButton).toHaveTextContent('Compare (2)');
        await fireEvent.click(compareButton);

        expect(onCompare).toHaveBeenCalledWith(['run-1', 'run-2']);
        expect(trackEvent).toHaveBeenCalledWith('model_evaluation_compared', {
            collection_id: 'collection-1',
            run_count: 2,
            task_type: 'object_detection'
        });
    });

    it('disables compare for runs of different task types', async () => {
        renderPanel({
            ...compareProps,
            evaluationRuns: [
                makeRun({ id: 'run-1', name: 'detection' }),
                makeRun({ id: 'run-2', name: 'classification', task_type: 'classification' })
            ]
        });

        for (const checkbox of screen.getAllByTestId('evaluation-run-compare-checkbox')) {
            await fireEvent.click(checkbox);
        }

        const compareButton = screen.getByTestId('compare-evaluation-runs-button');
        expect(compareButton).toBeDisabled();
        expect(compareButton).toHaveAttribute('title', 'Select runs of the same task type.');
    });
});
