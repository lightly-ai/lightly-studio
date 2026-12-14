import { fireEvent, render, screen } from '@testing-library/svelte';
import { vi } from 'vitest';
import GoalPicker from './GoalPicker.svelte';

it('lets the user choose a numeric goal when no collection restrictions are supplied', async () => {
    const onchoose = vi.fn();
    render(GoalPicker, { goal: 'diverse', disabled: false, onchoose });

    const trigger = screen.getByRole('button', { name: /Change goal/ });
    await fireEvent.click(trigger);
    await fireEvent.click(screen.getByRole('button', { name: /^Select by a numeric value/ }));

    expect(onchoose).toHaveBeenCalledWith('numeric');
    expect(trigger).toHaveAttribute('aria-expanded', 'false');
    expect(trigger).toHaveFocus();
});
