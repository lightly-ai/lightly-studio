import { fireEvent, render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import TooltipTestWrapper from './TooltipTestWrapper.test.svelte';

const CONTENT = 'Increase thumbnail size';

describe('Tooltip', () => {
    it('adds a Tab stop around content that cannot take the focus', async () => {
        render(TooltipTestWrapper, { noTriggerRole: false, content: CONTENT });

        await userEvent.tab();

        expect(document.activeElement).toHaveAttribute('role', 'button');
    });

    it('describes the wrapped control when the control takes the focus', async () => {
        render(TooltipTestWrapper, { noTriggerRole: true, content: CONTENT });

        await userEvent.tab();

        const control = screen.getByRole('button', { name: 'Zoom in' });
        expect(control).toHaveFocus();
        expect(control).toHaveAccessibleDescription(CONTENT);
    });

    it('describes the focused control when the content is set later', async () => {
        const { rerender } = render(TooltipTestWrapper, { noTriggerRole: true, content: '' });
        await userEvent.tab();

        await rerender({ content: CONTENT });

        expect(screen.getByRole('button', { name: 'Zoom in' })).toHaveAccessibleDescription(
            CONTENT
        );
    });

    it('keeps the description of a keyboard-focused control when the pointer leaves', async () => {
        render(TooltipTestWrapper, { noTriggerRole: true, content: CONTENT });
        await userEvent.tab();
        const control = screen.getByRole('button', { name: 'Zoom in' });

        await fireEvent.mouseLeave(control.parentElement!);

        expect(control).toHaveAccessibleDescription(CONTENT);
    });

});
