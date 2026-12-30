import { fireEvent, render, screen } from '@testing-library/svelte';
import { describe, expect, it, onTestFinished, vi } from 'vitest';
import PreviewDeleteButton from './PreviewDeleteButton.svelte';

const defaultProps = {
    bbox: { x: 10, y: 10, width: 90, height: 50 },
    label: 'Delete instance',
    index: 0,
    scale: 1,
    disabled: false,
    onDelete: vi.fn()
};

describe('PreviewDeleteButton', () => {
    it('deletes the instance on click', async () => {
        const onDelete = vi.fn();
        render(PreviewDeleteButton, { props: { ...defaultProps, onDelete } });

        await fireEvent.click(screen.getByRole('button', { name: 'Delete instance 1' }));

        expect(onDelete).toHaveBeenCalledOnce();
    });

    it('deletes the instance on Enter', async () => {
        const onDelete = vi.fn();
        render(PreviewDeleteButton, { props: { ...defaultProps, onDelete } });

        await fireEvent.keyDown(screen.getByRole('button'), { key: 'Enter' });

        expect(onDelete).toHaveBeenCalledOnce();
    });

    it('keeps a press from starting a box or a pan on the image below', async () => {
        const onImagePress = vi.fn();
        window.addEventListener('pointerdown', onImagePress);
        window.addEventListener('mousedown', onImagePress);
        onTestFinished(() => {
            window.removeEventListener('pointerdown', onImagePress);
            window.removeEventListener('mousedown', onImagePress);
        });
        render(PreviewDeleteButton, { props: defaultProps });

        await fireEvent.pointerDown(screen.getByRole('button'));
        await fireEvent.mouseDown(screen.getByRole('button'));

        expect(onImagePress).not.toHaveBeenCalled();
    });

    it('does not delete while the instances are saved', async () => {
        const onDelete = vi.fn();
        render(PreviewDeleteButton, { props: { ...defaultProps, disabled: true, onDelete } });
        const button = screen.getByRole('button');

        await fireEvent.click(button);
        await fireEvent.keyDown(button, { key: 'Enter' });

        expect(button).toHaveAttribute('aria-disabled', 'true');
        expect(onDelete).not.toHaveBeenCalled();
    });

    it('keeps its screen size at the top right of the box when zoomed out', () => {
        const { container } = render(PreviewDeleteButton, {
            props: { ...defaultProps, scale: 0.5 }
        });
        expect(container.querySelector('g')).toHaveAttribute(
            'transform',
            'translate(52 0) scale(2)'
        );
    });
});
