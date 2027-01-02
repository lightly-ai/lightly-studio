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
const unselected = { ...examples, value: undefined };
const withoutTags = { ...unselected, items: [] };
function tagState(status: ExampleTagState['status'], selection = examples): Story {
    return { args: { examples: { ...selection, status } } };
}

export const Selected: Story = {};
export const ChooseTag = tagState('idle', unselected);
export const LoadingTags = tagState('loading-tags', withoutTags);
export const TagLoadError = tagState('tags-error', withoutTags);
export const NoTags = tagState('no-tags', withoutTags);
export const MissingTag = tagState('missing', unselected);
export const Loading = tagState('loading-images');
export const Empty = tagState('empty');
export const Unembedded = tagState('unembedded');
export const Error: Story = {
    ...tagState('images-error'),
    play: async ({ canvas, userEvent }) => {
        await expect(canvas.getByRole('alert')).toHaveTextContent(
            'Could not load the example images.'
        );
        await userEvent.click(canvas.getByRole('button', { name: 'Retry' }));
        await expect(examples.retry).toHaveBeenCalledOnce();
    }
};

export const Video: Story = {
    args: { sampleType: 'video' },
    play: async ({ canvas }) => {
        await expect(canvas.getByText(/Videos with this tag guide the search/)).toBeVisible();
    }
};

export const VideoLoading: Story = {
    args: { sampleType: 'video', examples: { ...examples, status: 'loading-images' } },
    play: async ({ canvas }) => {
        await expect(canvas.getByRole('status')).toHaveTextContent('Loading example videos…');
    }
};

export const VideoError: Story = {
    args: { sampleType: 'video', examples: { ...examples, status: 'images-error' } },
    play: async ({ canvas }) => {
        await expect(canvas.getByRole('alert')).toHaveTextContent(
            'Could not load the example videos.'
        );
    }
};
