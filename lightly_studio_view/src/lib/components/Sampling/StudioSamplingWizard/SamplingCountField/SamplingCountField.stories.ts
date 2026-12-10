import type { Meta, StoryObj } from '@storybook/sveltekit';
import { expect, fn } from 'storybook/test';
import SamplingCountField from './SamplingCountField.svelte';

const meta = {
    title: 'Components/Sampling/SamplingCountField',
    component: SamplingCountField,
    args: { available: 12, count: 8, disabled: false, isError: false, onchange: fn() }
} satisfies Meta<typeof SamplingCountField>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Loaded: Story = {
    play: async ({ args, canvas, userEvent }) => {
        const input = canvas.getByRole('spinbutton');
        await userEvent.clear(input);
        await userEvent.type(input, '3');
        await expect(args.onchange).toHaveBeenLastCalledWith(3);
    }
};
export const Waiting: Story = { args: { available: undefined } };
export const Error: Story = { args: { available: undefined, isError: true } };
export const Disabled: Story = { args: { disabled: true } };
