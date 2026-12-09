<script module lang="ts">
    import { defineMeta } from '@storybook/addon-svelte-csf';
    import type { ComponentProps } from 'svelte';
    import Tooltip from './tooltip.svelte';

    const { Story } = defineMeta({
        title: 'Components/Primitives/Tooltip',
        component: Tooltip,
        tags: ['autodocs'],
        parameters: { layout: 'centered' },
        // The trigger sits at the top of the canvas, so a tooltip above it would be cut off.
        args: { position: 'bottom' },
        argTypes: {
            content: { control: 'text' },
            position: { control: 'select', options: ['top', 'bottom', 'left', 'right'] }
        }
    });
</script>

{#snippet keyValueLines()}
    <dl class="grid grid-cols-[auto_1fr] gap-x-2">
        <dt class="text-muted-foreground">camera</dt>
        <dd>front_left</dd>
        <dt class="text-muted-foreground">Tags</dt>
        <dd>train, reviewed</dd>
    </dl>
{/snippet}

<Story name="PlainText" args={{ content: 'Hidden fields: camera, Tags' }}>Hover me</Story>

<Story name="SnippetContent">
    {#snippet template(args: Partial<ComponentProps<typeof Tooltip>>)}
        <Tooltip {...args} content={keyValueLines}>Hover me</Tooltip>
    {/snippet}
</Story>
