import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';
import Stopwatch from './Stopwatch.svelte';

it('shows the time on hover and, on click, in a popover', async () => {
    const user = userEvent.setup();
    render(Stopwatch, { props: { seconds: 272.6, counting: true } });

    const trigger = screen.getByRole('button', { name: 'Your time on this file' });
    await user.hover(trigger);
    expect(await screen.findByText('Your time on this file: 4:32')).toBeDefined();

    await user.click(trigger);
    expect((await screen.findByTestId('active-time-value')).textContent).toBe('4:32');
});

it.each([
    [true, 'text-[#3bd99f]'],
    [false, 'text-muted-foreground']
])('is green only while counting (counting: %s)', (counting, color) => {
    render(Stopwatch, { props: { seconds: 0, counting } });
    expect(screen.getByTestId('active-time-stopwatch').classList).toContain(color);
});
