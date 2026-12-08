import { fireEvent, render, screen } from '@testing-library/svelte';
import { describe, expect, it, vi } from 'vitest';
import { createDefaultValues, SAM3_CHOICE } from '../autoLabelForm';
import AutoLabelDialog from './AutoLabelDialog.svelte';

const defaultProps = {
    values: createDefaultValues(SAM3_CHOICE, ['car']),
    models: [],
    sam3DisabledReason: null,
    sampleNoun: 'images',
    estimate: { matched_samples: 12, covered_samples: 4, samples_to_label: 8 },
    canStart: true,
    pending: false,
    onStart: vi.fn(),
    onClose: vi.fn()
};

describe('AutoLabelDialog', () => {
    it('shows the counts of the estimate and starts the run', async () => {
        const onStart = vi.fn();
        render(AutoLabelDialog, { ...defaultProps, onStart });

        expect(screen.getByText(/Label the 12 images/)).toBeInTheDocument();
        expect(screen.getByText(/4 images are already labeled/)).toBeInTheDocument();
        expect(screen.getByTestId('auto-label-prompts')).toHaveValue('car');
        await fireEvent.click(screen.getByRole('button', { name: 'Start: 8 images' }));
        expect(onStart).toHaveBeenCalledOnce();
    });

    it('disables the start button if the run cannot start', () => {
        render(AutoLabelDialog, { ...defaultProps, canStart: false });

        expect(screen.getByTestId('auto-label-start')).toBeDisabled();
    });

    it('shows the options of an own model without the SAM3 prompts', () => {
        render(AutoLabelDialog, {
            ...defaultProps,
            values: createDefaultValues('detector', []),
            models: [{ id: 'detector', task: 'object_detection', class_names: ['cat'] }]
        });

        expect(screen.queryByTestId('auto-label-prompts')).not.toBeInTheDocument();
        expect(screen.getByLabelText('Annotation classes to keep (optional)')).toBeInTheDocument();
        expect(screen.getByTestId('auto-label-source')).toHaveValue('detector');
    });

    it('turns on relabeling of the covered samples', async () => {
        const values = $state(createDefaultValues(SAM3_CHOICE, ['car']));
        render(AutoLabelDialog, { ...defaultProps, values });

        await fireEvent.click(screen.getByTestId('auto-label-relabel'));

        expect(values.relabel).toBe(true);
        expect(screen.getByText(/They are labeled again/)).toBeInTheDocument();
    });

    it('hides the relabel option if no sample is covered', () => {
        render(AutoLabelDialog, {
            ...defaultProps,
            estimate: { matched_samples: 12, covered_samples: 0, samples_to_label: 12 }
        });

        expect(screen.queryByTestId('auto-label-covered')).not.toBeInTheDocument();
    });
});
