import type { Meta, StoryObj } from '@storybook/sveltekit';
import { expect, fn } from 'storybook/test';
import GoalPicker from './GoalPicker.svelte';

const meta = {
    title: 'Components/Sampling/GoalPicker',
    component: GoalPicker,
    args: { goal: 'diverse', disabled: false, onchoose: fn() }
} satisfies Meta<typeof GoalPicker>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Closed: Story = {};
export const Disabled: Story = { args: { disabled: true } };
export const Expanded: Story = {
    args: { goal: 'outliers' },
    play: async ({ canvas, userEvent }) => {
        await userEvent.click(canvas.getByRole('button', { name: /Change goal/ }));
        const selected = canvas.getByRole('button', { name: /Find outliers/, pressed: true });
        const unavailable = canvas.getByRole('button', { name: /Diverse and representative/ });
        await expect(selected).toBeVisible();
        await expect(unavailable).toBeDisabled();
    }
};

export const Custom: Story = {
    args: { goal: 'custom' },
    play: async ({ canvas, userEvent }) => {
        await userEvent.click(
            canvas.getByRole('button', { name: /Change goal: Custom combination/ })
        );
        await expect(canvas.queryByRole('button', { pressed: true })).toBeNull();
    }
};
