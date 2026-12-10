import type { Meta, StoryObj } from '@storybook/sveltekit';
import { readable } from 'svelte/store';
import { expect, fn } from 'storybook/test';
import type { SelectionExtensionState } from '../useSelectionExtension/useSelectionExtension';
import SelectionExtension from './SelectionExtension.svelte';

const date = new Date('2026-01-01');
const tag = { tag_id: 'keepers', name: 'Keepers', created_at: date, updated_at: date };
const tagList = {
    tags: readable([tag]),
    isLoading: readable(false),
    error: readable<Error | null>(null),
    loadTags: fn<() => Promise<void>>()
};
const eligible: SelectionExtensionState = {
    value: tag.tag_id,
    tagId: tag.tag_id,
    supported: true,
    available: 10,
    remaining: 7,
    availability: { status: 'eligible', count: 7 },
    tagList,
    retry: fn<SelectionExtensionState['retry']>()
};
const meta = {
    title: 'Components/Sampling/SelectionExtension',
    component: SelectionExtension,
    args: { extension: eligible, disabled: false, onchange: fn() }
} satisfies Meta<typeof SelectionExtension>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Eligible: Story = {
    play: async ({ args, canvas, userEvent }) => {
        await expect(canvas.getByText('3 images kept.')).toBeVisible();
        await userEvent.click(canvas.getByRole('checkbox'));
        await expect(args.onchange).toHaveBeenCalledWith(undefined);
    }
};
export const LoadingTags: Story = {
    args: { extension: { ...eligible, tagList: { ...tagList, isLoading: readable(true) } } }
};
export const TagLoadError: Story = {
    args: {
        extension: { ...eligible, tagList: { ...tagList, error: readable(new Error('Offline')) } }
    },
    play: async ({ canvas, userEvent }) => {
        await userEvent.click(canvas.getByRole('button', { name: 'Retry' }));
        await expect(tagList.loadTags).toHaveBeenCalled();
    }
};
export const UnsupportedGoal: Story = {
    args: { extension: { ...eligible, supported: false } }
};
