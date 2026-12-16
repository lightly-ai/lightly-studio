import { fireEvent, render, screen } from '@testing-library/svelte';
import { describe, expect, it, vi } from 'vitest';
import ExampleBoxControls from './ExampleBoxControls.svelte';

const defaultProps = {
    isDrawingBox: false,
    onDrawBoxChange: vi.fn(),
    boxCount: 0,
    isSaving: false,
    isGenerating: false,
    onRemoveBox: vi.fn(),
    onClearBoxes: vi.fn()
};

describe('ExampleBoxControls', () => {
    it('explains the example box, starts drawing it, and cancels', async () => {
        const onDrawBoxChange = vi.fn();
        const { rerender } = render(ExampleBoxControls, {
            props: { ...defaultProps, onDrawBoxChange }
        });

        expect(screen.getByText('Optional. Helps the text find more.')).toBeVisible();
        await fireEvent.click(screen.getByRole('button', { name: 'Add example box' }));
        expect(onDrawBoxChange).toHaveBeenCalledWith(true);

        await rerender({ isDrawingBox: true });
        expect(screen.getByText('Drag around one object to find more like it.')).toBeVisible();
        await fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
        expect(onDrawBoxChange).toHaveBeenLastCalledWith(false);
    });

    it('shows a chip for each example that removes that example', async () => {
        const onRemoveBox = vi.fn();
        render(ExampleBoxControls, { props: { ...defaultProps, boxCount: 2, onRemoveBox } });

        const examples = screen.getAllByRole('button', { name: /Remove example/ });
        expect(examples[0]).toHaveTextContent('Example 1');
        expect(examples[1]).toHaveTextContent('Example 2');
        await fireEvent.click(examples[0]);
        await fireEvent.click(examples[1]);
        expect(onRemoveBox).toHaveBeenNthCalledWith(1, 0);
        expect(onRemoveBox).toHaveBeenNthCalledWith(2, 1);
    });

    it('clears all boxes', async () => {
        const onClearBoxes = vi.fn();
        render(ExampleBoxControls, { props: { ...defaultProps, boxCount: 1, onClearBoxes } });

        await fireEvent.click(screen.getByRole('button', { name: 'Clear all' }));
        expect(onClearBoxes).toHaveBeenCalledOnce();
    });

    it('shows no chips without boxes', () => {
        render(ExampleBoxControls, { props: defaultProps });

        expect(screen.queryByRole('button', { name: /Remove example/ })).toBeNull();
        expect(screen.queryByRole('button', { name: 'Clear all' })).toBeNull();
    });

    it('blocks box changes during a save', () => {
        render(ExampleBoxControls, { props: { ...defaultProps, boxCount: 1, isSaving: true } });

        expect(screen.getByRole('button', { name: 'Add example box' })).toBeDisabled();
        expect(screen.getByRole('button', { name: 'Remove example 1' })).toBeDisabled();
        expect(screen.getByRole('button', { name: 'Clear all' })).toBeDisabled();
    });

    // Removing a box cancels the running search, so only adding one is blocked.
    it('blocks adding a box during a search', () => {
        render(ExampleBoxControls, { props: { ...defaultProps, boxCount: 1, isGenerating: true } });

        expect(screen.getByRole('button', { name: 'Add example box' })).toBeDisabled();
        expect(screen.getByRole('button', { name: 'Remove example 1' })).toBeEnabled();
        expect(screen.getByRole('button', { name: 'Clear all' })).toBeEnabled();
    });
});
