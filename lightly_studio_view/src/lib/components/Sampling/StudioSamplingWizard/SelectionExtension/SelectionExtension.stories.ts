import type { Meta, StoryObj } from '@storybook/sveltekit';
import { fromStore, readable, writable } from 'svelte/store';
import { expect, fn } from 'storybook/test';
import type { SelectionExtensionState } from '../useSelectionExtension/useSelectionExtension';
import SelectionExtension from './SelectionExtension.svelte';

const FILTERED_IMAGES = 10;
const KEPT_IMAGES = 3;
const REMAINING_IMAGES = FILTERED_IMAGES - KEPT_IMAGES;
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
    available: FILTERED_IMAGES,
    remaining: REMAINING_IMAGES,
    availability: { status: 'eligible', count: REMAINING_IMAGES, retained: KEPT_IMAGES },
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
    play: async ({ canvas }) => {
        await expect(canvas.getByText(`${KEPT_IMAGES} images kept.`)).toBeVisible();
        await expect(canvas.getByRole('checkbox')).toBeChecked();
    }
};
export const LoadingTags: Story = {
    args: { extension: { ...eligible, tagList: { ...tagList, isLoading: readable(true) } } }
};
export const TagLoadError: Story = {
    render: (args) => {
        const error = writable<Error | null>(new Error('Offline'));
        const retryableTags = {
            ...args.extension.tagList,
            error,
            loadTags: async () => error.set(null)
        };
        return {
            Component: SelectionExtension,
            props: { ...args, extension: { ...args.extension, tagList: retryableTags } }
        };
    }
};
export const RetryTagLoad: Story = {
    ...TagLoadError,
    play: async ({ canvas, userEvent }) => {
        await expect(canvas.getByRole('alert')).toHaveTextContent(
            'Could not load the selection tags.'
        );
        await userEvent.click(canvas.getByRole('button', { name: 'Retry' }));
        await expect(
            await canvas.findByRole('button', { name: 'Selection to extend' })
        ).toBeVisible();
        await expect(canvas.queryByRole('alert')).not.toBeInTheDocument();
    }
};
function retryableAvailability(extension: SelectionExtensionState): SelectionExtensionState {
    const availability = fromStore(
        writable<SelectionExtensionState['availability']>({ status: 'error', count: null })
    );
    return {
        ...extension,
        get availability() {
            return availability.current;
        },
        retry: () => {
            availability.current = extension.availability;
            return extension.retry();
        }
    };
}
export const RetryAvailability: Story = {
    render: (args) => ({
        Component: SelectionExtension,
        props: { ...args, extension: retryableAvailability(args.extension) }
    }),
    play: async ({ args, canvas, userEvent }) => {
        await expect(
            canvas.getByText('Unable to validate this preselected tag. Please retry.')
        ).toBeVisible();
        await userEvent.click(canvas.getByRole('button', { name: 'Retry' }));
        await expect(args.extension.retry).toHaveBeenCalledOnce();
        await expect(await canvas.findByText(`${KEPT_IMAGES} images kept.`)).toBeVisible();
    }
};
export const UnsupportedGoal: Story = {
    args: { extension: { ...eligible, supported: false } }
};
