<script module lang="ts">
    import { defineMeta } from '@storybook/addon-svelte-csf';
    import { expect, fn } from 'storybook/test';
    import { fromStore, writable } from 'svelte/store';
    import SamplingCountField from './SamplingCountField.svelte';

    const VIEW_SIZE = 12;
    const DEFAULT_COUNT = 8;
    const ADDITIONAL_LIMIT = 3;
    const { Story } = defineMeta({
        title: 'Components/Sampling/SamplingCountField',
        component: SamplingCountField,
        args: {
            sampleType: 'image',
            available: VIEW_SIZE,
            count: DEFAULT_COUNT,
            disabled: false,
            isError: false,
            onchange: fn()
        }
    });
</script>

<Story
    name="Loaded"
    play={async ({ args, canvas, userEvent }) => {
        const input = canvas.getByRole('spinbutton');
        await userEvent.clear(input);
        const editedCount = DEFAULT_COUNT - 1;
        await userEvent.type(input, String(editedCount));
        await expect(args.onchange).toHaveBeenLastCalledWith(editedCount);
    }}
/>
<Story name="Waiting" args={{ available: undefined }} />
<Story name="Error" args={{ available: undefined, isError: true }} />
<Story name="Disabled" args={{ disabled: true }} />
<Story
    name="Additional images"
    args={{ count: ADDITIONAL_LIMIT, additional: ADDITIONAL_LIMIT }}
    play={async ({ args, canvas, userEvent }) => {
        const input = canvas.getByRole('spinbutton', { name: 'Additional images' });
        await expect(input).toHaveValue(args.count);
        await expect(input).toHaveAttribute('max', String(ADDITIONAL_LIMIT));
        await userEvent.clear(input);
        await userEvent.type(input, String(ADDITIONAL_LIMIT + 1));
        await expect(input).toHaveAttribute('aria-invalid', 'true');
        await expect(input).toHaveAccessibleDescription(/Enter 3 or fewer additional images/);
    }}
>
    {#snippet template(args)}
        {@const count = fromStore(writable(args.count))}
        <SamplingCountField
            {...args}
            count={count.current}
            onchange={(value) => (count.current = value)}
        />
    {/snippet}
</Story>

<Story
    name="Maximum includes kept images"
    args={{ isMaximum: true, kept: 2, count: 1 }}
    play={async ({ canvas }) => {
        const input = canvas.getByRole('spinbutton', { name: 'Maximum images to keep' });
        await expect(input).toHaveAttribute('min', '2');
        await expect(input).toHaveAccessibleDescription(/at least 2/);
    }}
/>

<Story
    name="Videos"
    args={{ sampleType: 'video' }}
    play={async ({ canvas }) => {
        const input = canvas.getByRole('spinbutton', { name: 'Number of videos' });
        await expect(input).toHaveAccessibleDescription('12 videos in the current view.');
    }}
/>
