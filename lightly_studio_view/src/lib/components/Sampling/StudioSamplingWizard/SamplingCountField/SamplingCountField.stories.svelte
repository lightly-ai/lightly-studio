<script module lang="ts">
    import { defineMeta } from '@storybook/addon-svelte-csf';
    import { expect, fn } from 'storybook/test';
    import SamplingCountField from './SamplingCountField.svelte';

    const VIEW_SIZE = 12;
    const DEFAULT_COUNT = 8;
    const ADDITIONAL_LIMIT = 3;
    const { Story } = defineMeta({
        title: 'Components/Sampling/SamplingCountField',
        component: SamplingCountField,
        args: {
            available: VIEW_SIZE,
            count: DEFAULT_COUNT,
            disabled: false,
            isError: false,
            onchange: fn()
        }
    });
</script>

<script lang="ts">
    let count = $state<number | undefined>(1);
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
    args={{ additional: ADDITIONAL_LIMIT }}
    play={async ({ canvas, userEvent }) => {
        const input = canvas.getByRole('spinbutton', { name: 'Additional images' });
        await expect(input).toHaveAttribute('max', String(ADDITIONAL_LIMIT));
        await userEvent.clear(input);
        await userEvent.type(input, String(ADDITIONAL_LIMIT + 1));
        await expect(input).toHaveAttribute('aria-invalid', 'true');
        await expect(input).toHaveAccessibleDescription(/Enter 3 or fewer additional images/);
    }}
>
    {#snippet template(args)}
        <SamplingCountField {...args} {count} onchange={(value) => (count = value)} />
    {/snippet}
</Story>
