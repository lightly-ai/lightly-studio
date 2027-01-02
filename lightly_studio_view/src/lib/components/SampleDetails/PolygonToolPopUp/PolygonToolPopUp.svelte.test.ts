import { fireEvent, render } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { PolygonOutput } from '#lib/contexts/SampleDetailsToolbar.svelte.ts';
import PolygonToolPopUp from './PolygonToolPopUp.svelte';

const mockContext = $state({
    polygon: { output: 'polygon' as PolygonOutput }
});

vi.mock('#lib/contexts/SampleDetailsToolbar.svelte.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    useSampleDetailsToolbarContext: () => ({
        context: mockContext,
        setPolygonOutput: (output: PolygonOutput) => {
            mockContext.polygon.output = output;
        }
    })
}));

vi.mock('#lib/contexts/SampleDetailsAnnotation.svelte.ts', () => ({
    useAnnotationLabelContext: () => ({
        context: { annotationId: 'mask-1', isDrawing: false, isOnAnnotationDetailsView: false },
        setAnnotationId: vi.fn(),
        setLastCreatedAnnotationId: vi.fn()
    })
}));

const bothOutputs = { allowedOutputs: ['polygon', 'mask'] as PolygonOutput[] };

describe('PolygonToolPopUp', () => {
    beforeEach(() => {
        mockContext.polygon.output = 'polygon';
    });

    it('saves polygons by default and explains the choice, without the Done button', () => {
        const { getByLabelText, getByText, queryByLabelText } = render(PolygonToolPopUp, {
            props: bothOutputs
        });

        expect(getByLabelText('Save as polygon')).toHaveAttribute('aria-pressed', 'true');
        expect(getByText('Saves a polygon. You can edit its vertices later.')).toBeInTheDocument();
        expect(queryByLabelText('Done')).not.toBeInTheDocument();
    });

    it('switches to masks and shows the Done button, without an erase option', async () => {
        const { getByLabelText, getByText, queryByText } = render(PolygonToolPopUp, {
            props: bothOutputs
        });

        await fireEvent.click(getByLabelText('Save as mask'));

        expect(mockContext.polygon.output).toBe('mask');
        expect(getByText('Fills the polygon area into a segmentation mask.')).toBeInTheDocument();
        expect(getByLabelText('Done')).toBeInTheDocument();
        expect(queryByText('Erase')).not.toBeInTheDocument();
    });

    it('disables an output that the view does not allow', () => {
        mockContext.polygon.output = 'mask';
        const { getByLabelText } = render(PolygonToolPopUp, {
            props: { allowedOutputs: ['mask'] }
        });

        expect(getByLabelText('Save as polygon')).toBeDisabled();
        expect(getByLabelText('Save as mask')).toHaveAttribute('aria-pressed', 'true');
    });
});
