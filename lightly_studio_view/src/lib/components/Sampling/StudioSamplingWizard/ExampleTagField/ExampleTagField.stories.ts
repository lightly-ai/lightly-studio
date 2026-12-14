import type { Meta, StoryObj } from '@storybook/sveltekit';
import { expect, fn } from 'storybook/test';
import ExampleTagField from './ExampleTagField.svelte';
import type { ExampleTagState } from './useExampleTag.svelte';

const examples: ExampleTagState = {
    items: [{ value: 'rural', label: 'Rural roads' }],
    value: 'rural',
    status: 'ready',
    retry: fn()
};
const meta = {
    title: 'Components/Sampling/ExampleTagField',
    component: ExampleTagField,
    args: { examples, disabled: false, onchange: fn() }
} satisfies Meta<typeof ExampleTagField>;
export default meta;
type Story = StoryObj<typeof meta>;
export const Selected: Story = {};
export const Loading: Story = { args: { examples: { ...examples, status: 'loading-images' } } };
export const Empty: Story = { args: { examples: { ...examples, status: 'empty' } } };
export const Error: Story = {
    args: { examples: { ...examples, status: 'images-error' } },
    play: async ({ canvas, userEvent }) => {
        await expect(canvas.getByRole('alert')).toHaveTextContent(
            'Could not load the example images.'
        );
        await userEvent.click(canvas.getByRole('button', { name: 'Retry' }));
        await expect(examples.retry).toHaveBeenCalledOnce();
    }
};
