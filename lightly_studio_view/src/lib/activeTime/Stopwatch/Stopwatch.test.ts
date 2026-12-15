import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import Stopwatch from './Stopwatch.svelte';

const defaultProps = {
    seconds: 0,
    counting: false,
    paused: false,
    onPause: () => {},
    onResume: () => {}
};

it('shows the time on hover and, on click, in a popover', async () => {
    const user = userEvent.setup();
    render(Stopwatch, { props: { ...defaultProps, seconds: 272.6, counting: true } });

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
    render(Stopwatch, { props: { ...defaultProps, counting } });
    expect(screen.getByTestId('active-time-stopwatch').classList).toContain(color);
});

it('pauses from the popover', async () => {
    const user = userEvent.setup();
    const onPause = vi.fn();
    render(Stopwatch, { props: { ...defaultProps, counting: true, onPause } });
    expect(screen.queryByTestId('active-time-paused-mark')).toBeNull();

    await user.click(screen.getByRole('button', { name: 'Your time on this file' }));
    await user.click(await screen.findByRole('button', { name: 'Pause' }));
    expect(onPause).toHaveBeenCalledOnce();
});

it('shows the paused look and resumes from the popover', async () => {
    const user = userEvent.setup();
    const onResume = vi.fn();
    render(Stopwatch, { props: { ...defaultProps, seconds: 90, paused: true, onResume } });
    const trigger = screen.getByTestId('active-time-stopwatch');
    expect(trigger.dataset.paused).toBe('true');
    expect(trigger.dataset.counting).toBe('false');
    expect(screen.getByTestId('active-time-paused-mark')).toBeDefined();

    await user.click(trigger);
    expect((await screen.findByTestId('active-time-value')).dataset.paused).toBe('true');
    await user.click(screen.getByRole('button', { name: 'Resume' }));
    expect(onResume).toHaveBeenCalledOnce();
});
