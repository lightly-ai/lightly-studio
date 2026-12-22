import { render, screen } from '@testing-library/svelte';
import { describe, expect, it, vi } from 'vitest';
import SmartSelectPopUp from './SmartSelectPopUp.svelte';

vi.mock('#lib/hooks/useAnnotationLabels/useAnnotationLabels.ts', () => ({
    useAnnotationLabels: () => ({ data: [], isLoading: false })
}));

const defaultProps = {
    collectionId: 'collection-1',
    saveAs: 'mask' as const,
    onSaveAsChange: vi.fn(),
    annotationClass: null,
    onAnnotationClassChange: vi.fn(),
    canSave: false,
    isPending: false,
    needsPositivePoint: false,
    hasPoints: false,
    onSave: vi.fn(),
    onClear: vi.fn()
};

describe('SmartSelectPopUp', () => {
    it('shows how to place prompts', () => {
        render(SmartSelectPopUp, { props: defaultProps });
        expect(
            screen.getByRole('combobox', { name: 'Annotation class Choose a class' })
        ).toBeVisible();
        expect(screen.getByText('Click an object or drag a box around it.')).toBeInTheDocument();
    });

    it('shows refinement instructions and the output type for a point preview', () => {
        render(SmartSelectPopUp, {
            props: { ...defaultProps, canSave: true, hasPoints: true, saveAs: 'box' }
        });
        expect(screen.getByText(/Shift-click to exclude/)).toBeVisible();
        expect(screen.getByRole('button', { name: 'Save box' })).toBeEnabled();
    });

    it('does not offer refinement for a box preview', () => {
        render(SmartSelectPopUp, { props: { ...defaultProps, canSave: true } });
        expect(screen.getByText('Click an object or drag a box around it.')).toBeVisible();
        expect(screen.queryByText(/Shift-click to exclude/)).not.toBeInTheDocument();
    });

    it('shows that the preview is loading', () => {
        render(SmartSelectPopUp, { props: { ...defaultProps, isPending: true } });
        expect(screen.getByText('Loading the preview...')).toBeInTheDocument();
    });

    it('asks for a positive point', () => {
        render(SmartSelectPopUp, { props: { ...defaultProps, needsPositivePoint: true } });
        expect(screen.getByText('Click the object to add a point first.')).toBeInTheDocument();
    });
});
