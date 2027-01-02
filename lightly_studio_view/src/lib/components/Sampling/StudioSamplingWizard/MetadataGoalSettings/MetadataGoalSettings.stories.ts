import type { Meta, StoryObj } from '@storybook/sveltekit';
import { expect, fn, within } from 'storybook/test';
import MetadataGoalSettings from './MetadataGoalSettings.svelte';

const settings = { balance: 'field:weather', numeric: 'confidence', numericStrength: 1 };
const meta = {
    title: 'Components/Sampling/MetadataGoalSettings',
    component: MetadataGoalSettings,
    args: { goal: 'balance', settings, items: [], disabled: false, onchange: fn() }
} satisfies Meta<typeof MetadataGoalSettings>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Balance: Story = { args: { items: [{ value: 'field:weather', label: 'weather' }] } };
export const Numeric: Story = {
    args: { goal: 'numeric', items: [{ value: 'confidence', label: 'confidence' }] },
    play: async ({ args, canvas, userEvent }) => {
        await userEvent.click(canvas.getByRole('button', { name: 'Prefer' }));
        const lower = await within(document.body).findByRole('option', { name: 'Lower values' });
        await userEvent.click(lower);
        await expect(args.onchange).toHaveBeenCalledWith({ numericStrength: -1 });
    }
};
export const Unavailable: Story = { args: { reason: 'Could not load sampling options.' } };

export const MissingValues: Story = {
    args: {
        ...Numeric.args,
        reason: 'Some images in this view have no value for confidence. Choose another field or narrow the view.'
    }
};

export const CoverageError: Story = {
    args: { ...Numeric.args, reason: 'Could not check numeric field coverage.', onretry: fn() },
    play: async ({ args, canvas, userEvent }) => {
        await expect(canvas.getByRole('status')).toHaveTextContent(
            'Could not check numeric field coverage.'
        );
        await userEvent.click(canvas.getByRole('button', { name: 'Retry' }));
        await expect(args.onretry).toHaveBeenCalledOnce();
    }
};
