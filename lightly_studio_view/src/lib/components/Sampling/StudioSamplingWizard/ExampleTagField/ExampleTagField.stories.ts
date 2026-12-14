import type { Meta, StoryObj } from '@storybook/sveltekit';
import { expect, fn } from 'storybook/test';
import ExampleTagField from './ExampleTagField.svelte';
import type { ExampleTagState } from './useExampleTag';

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
const unselected = { ...examples, value: undefined };
export const ChooseTag: Story = { args: { examples: { ...unselected, status: 'idle' } } };
export const LoadingTags: Story = {
    args: { examples: { ...unselected, status: 'loading-tags', items: [] } }
};
export const TagLoadError: Story = {
    args: { examples: { ...unselected, status: 'tags-error', items: [] } }
};
export const NoTags: Story = {
    args: { examples: { ...unselected, status: 'no-tags', items: [] } }
};
export const MissingTag: Story = { args: { examples: { ...unselected, status: 'missing' } } };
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
