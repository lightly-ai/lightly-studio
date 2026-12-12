import { render, screen } from '@testing-library/svelte';
import type { ComponentProps } from 'svelte';
import { describe, expect, it, vi } from 'vitest';
import FindInstancesPopUp from './FindInstancesPopUp.svelte';

vi.mock('$lib/hooks/useAnnotationLabels/useAnnotationLabels', () => ({
    useAnnotationLabels: () => ({ data: [], isLoading: false })
}));

type Instances = ComponentProps<typeof FindInstancesPopUp>['instances'];

const makeInstances = ({ predictions = 0, isEmptyResult = false }) =>
    ({
        searchArea: null,
        predictions: Array(predictions).fill({}),
        isGenerating: false,
        isEmptyResult,
        canGenerate: true,
        canSave: predictions > 0,
        generate: vi.fn(),
        save: vi.fn()
    }) as unknown as Instances;

const defaultProps = {
    collectionId: 'collection-1',
    prompt: '',
    onPromptChange: vi.fn(),
    annotationClass: null,
    onAnnotationClassChange: vi.fn(),
    saveAs: 'mask' as const,
    onSaveAsChange: vi.fn(),
    isDrawingBox: false,
    onDrawBoxChange: vi.fn(),
    instances: makeInstances({}),
    onClear: vi.fn()
};

describe('FindInstancesPopUp', () => {
    it('updates the save action with the output type and remaining count', async () => {
        const { rerender } = render(FindInstancesPopUp, {
            props: { ...defaultProps, instances: makeInstances({ predictions: 3 }) }
        });
        expect(screen.getByRole('button', { name: 'Save 3 masks' })).toBeVisible();

        await rerender({
            ...defaultProps,
            saveAs: 'box',
            instances: makeInstances({ predictions: 2 })
        });
        expect(screen.getByRole('button', { name: 'Save 2 boxes' })).toBeVisible();

        await rerender({
            ...defaultProps,
            saveAs: 'box',
            instances: makeInstances({ predictions: 1 })
        });
        expect(screen.getByRole('button', { name: 'Save box' })).toBeVisible();
    });

    it('shows save controls after searching and explains when a match needs a class', async () => {
        const { rerender } = render(FindInstancesPopUp, { props: defaultProps });
        expect(screen.getByLabelText('What do you want to find?')).toBeVisible();
        expect(screen.queryByRole('button', { name: 'Save mask' })).toBeNull();
        await rerender({ ...defaultProps, instances: makeInstances({ predictions: 1 }) });
        expect(screen.getByText('Choose an annotation class to save.')).toBeVisible();
    });

    it('says when a search finds no instances', () => {
        render(FindInstancesPopUp, {
            props: { ...defaultProps, instances: makeInstances({ isEmptyResult: true }) }
        });
        expect(screen.getByText(/No matches\./)).toBeInTheDocument();
    });
});
