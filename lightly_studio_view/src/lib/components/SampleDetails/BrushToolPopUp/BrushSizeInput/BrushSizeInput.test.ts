import { fireEvent, render, screen } from '@testing-library/svelte';
import { describe, expect, it, vi } from 'vitest';
import BrushSizeInput from './BrushSizeInput.svelte';

describe('BrushSizeInput', () => {
    it('shows the size in px and the slider at its log position', () => {
        render(BrushSizeInput, { props: { size: 37, onChange: vi.fn() } });

        expect(screen.getByLabelText('Brush size in pixels')).toHaveValue(37);
        expect(screen.getByText('px')).toBeInTheDocument();
        expect(screen.getByRole('slider', { name: 'Brush size' })).toHaveValue('581');
    });

    it('reports the brush size in px as the slider value text', async () => {
        const { rerender } = render(BrushSizeInput, { props: { size: 22, onChange: vi.fn() } });
        const slider = screen.getByRole('slider', { name: 'Brush size' });

        expect(slider).toHaveAttribute('aria-valuetext', '22 px');

        await rerender({ size: 37, onChange: vi.fn() });

        expect(slider).toHaveAttribute('aria-valuetext', '37 px');
    });

    it('applies a typed size on Enter', async () => {
        const onChange = vi.fn();
        render(BrushSizeInput, { props: { size: 100, onChange } });
        const field = screen.getByLabelText('Brush size in pixels');

        await fireEvent.input(field, { target: { value: '37' } });
        expect(onChange).not.toHaveBeenCalled();
        await fireEvent.keyDown(field, { key: 'Enter' });

        expect(onChange).toHaveBeenCalledWith(37);
    });

    it('applies a typed size on blur', async () => {
        const onChange = vi.fn();
        render(BrushSizeInput, { props: { size: 100, onChange } });
        const field = screen.getByLabelText('Brush size in pixels');

        await fireEvent.input(field, { target: { value: '1' } });
        await fireEvent.blur(field);

        expect(onChange).toHaveBeenCalledWith(1);
    });

    it('clamps a typed size above 500 px', async () => {
        const onChange = vi.fn();
        render(BrushSizeInput, { props: { size: 100, onChange } });
        const field = screen.getByLabelText('Brush size in pixels');

        await fireEvent.input(field, { target: { value: '900' } });
        await fireEvent.keyDown(field, { key: 'Enter' });

        expect(onChange).toHaveBeenCalledWith(500);
        expect(field).toHaveValue(500);
    });

    it('goes back to the last size for empty input', async () => {
        const onChange = vi.fn();
        render(BrushSizeInput, { props: { size: 100, onChange } });
        const field = screen.getByLabelText('Brush size in pixels');

        await fireEvent.input(field, { target: { value: '' } });
        await fireEvent.blur(field);

        expect(onChange).not.toHaveBeenCalled();
        expect(field).toHaveValue(100);
    });

    it('steps by 1 with the arrow keys and by 10 with Shift', async () => {
        const onChange = vi.fn();
        render(BrushSizeInput, { props: { size: 100, onChange } });
        const field = screen.getByLabelText('Brush size in pixels');

        await fireEvent.keyDown(field, { key: 'ArrowUp' });
        expect(onChange).toHaveBeenLastCalledWith(101);

        await fireEvent.keyDown(field, { key: 'ArrowDown', shiftKey: true });
        expect(onChange).toHaveBeenLastCalledWith(91);
    });

    it('keeps arrow steps within 1 to 500 px', async () => {
        const onChange = vi.fn();
        render(BrushSizeInput, { props: { size: 1, onChange } });
        const field = screen.getByLabelText('Brush size in pixels');

        await fireEvent.keyDown(field, { key: 'ArrowDown', shiftKey: true });

        expect(onChange).not.toHaveBeenCalled();
        expect(field).toHaveValue(1);
    });

    it('applies the slider position on the log scale', async () => {
        const onChange = vi.fn();
        render(BrushSizeInput, { props: { size: 100, onChange } });

        await fireEvent.input(screen.getByRole('slider', { name: 'Brush size' }), {
            target: { value: '1000' }
        });

        expect(onChange).toHaveBeenCalledWith(500);
    });

    it('applies a typed size once on Enter followed by blur', async () => {
        const onChange = vi.fn();
        const { rerender } = render(BrushSizeInput, { props: { size: 100, onChange } });
        const field = screen.getByLabelText('Brush size in pixels');

        await fireEvent.input(field, { target: { value: '37' } });
        await fireEvent.keyDown(field, { key: 'Enter' });
        await rerender({ size: 37, onChange });
        await fireEvent.blur(field);

        expect(onChange).toHaveBeenCalledOnce();
    });

    it('steps the slider by 1 px with the arrow keys', async () => {
        const onChange = vi.fn();
        render(BrushSizeInput, { props: { size: 1, onChange } });
        const slider = screen.getByRole('slider', { name: 'Brush size' });

        await fireEvent.keyDown(slider, { key: 'ArrowRight' });

        expect(onChange).toHaveBeenCalledWith(2);
        expect(slider).toHaveValue('112');
    });

    it('steps the slider by 10 px with Shift and the arrow keys', async () => {
        const onChange = vi.fn();
        render(BrushSizeInput, { props: { size: 100, onChange } });

        await fireEvent.keyDown(screen.getByRole('slider', { name: 'Brush size' }), {
            key: 'ArrowLeft',
            shiftKey: true
        });

        expect(onChange).toHaveBeenCalledWith(90);
    });

    it('keeps the slider where it was dragged', async () => {
        const onChange = vi.fn();
        const { rerender } = render(BrushSizeInput, { props: { size: 1, onChange } });
        const slider = screen.getByRole('slider', { name: 'Brush size' });

        await fireEvent.input(slider, { target: { value: '66' } });
        await rerender({ size: 2, onChange });

        expect(onChange).toHaveBeenCalledWith(2);
        expect(slider).toHaveValue('66');
    });

    it('shows a new size from outside', async () => {
        const { rerender } = render(BrushSizeInput, { props: { size: 100, onChange: vi.fn() } });

        await rerender({ size: 110, onChange: vi.fn() });

        expect(screen.getByLabelText('Brush size in pixels')).toHaveValue(110);
        expect(screen.getByRole('slider', { name: 'Brush size' })).toHaveValue('756');
    });
});
