import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import TooltipTestWrapper from './TooltipTestWrapper.test.svelte';

describe('Tooltip', () => {
    it('adds a Tab stop around content that cannot take the focus', async () => {
        render(TooltipTestWrapper, { noTriggerRole: false });

        await userEvent.tab();

        expect(document.activeElement).toHaveAttribute('role', 'button');
    });

    it('describes the wrapped control when the control takes the focus', async () => {
        render(TooltipTestWrapper, { noTriggerRole: true });

        await userEvent.tab();

        const control = screen.getByRole('button', { name: 'Zoom in' });
        expect(control).toHaveFocus();
        expect(control).toHaveAccessibleDescription('Increase thumbnail size');
    });
});
