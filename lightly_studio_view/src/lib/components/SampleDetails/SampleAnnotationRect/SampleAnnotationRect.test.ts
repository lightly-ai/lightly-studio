import { fireEvent, render, screen } from '@testing-library/svelte';
import { describe, expect, it, vi } from 'vitest';
import BrushSizeInput from '../BrushToolPopUp/BrushSizeInput/BrushSizeInput.svelte';
import SampleAnnotationRect from './SampleAnnotationRect.svelte';

describe('SampleAnnotationRect', () => {
    it('applies a typed brush size before the tool handles the pointer down', async () => {
        let brushSize = 100;
        const stampedSizes: number[] = [];
        render(BrushSizeInput, {
            props: { size: brushSize, onChange: (size: number) => (brushSize = size) }
        });
        const { container } = render(SampleAnnotationRect, {
            props: {
                sample: { width: 100, height: 100 },
                cursor: 'crosshair',
                onpointerdown: () => stampedSizes.push(brushSize)
            }
        });
        const field = screen.getByLabelText('Brush size in pixels');
        field.focus();

        await fireEvent.input(field, { target: { value: '1' } });
        await fireEvent.pointerDown(container.querySelector('rect')!);

        expect(stampedSizes).toEqual([1]);
    });

    it('calls the pointer down handler when no field has focus', async () => {
        const onpointerdown = vi.fn();
        const { container } = render(SampleAnnotationRect, {
            props: { sample: { width: 100, height: 100 }, cursor: 'crosshair', onpointerdown }
        });

        await fireEvent.pointerDown(container.querySelector('rect')!);

        expect(onpointerdown).toHaveBeenCalledOnce();
    });
});
