<script module lang="ts">
    import { defineMeta } from '@storybook/addon-svelte-csf';
    import ExtensionSlot from './ExtensionSlot.svelte';

    const { Story } = defineMeta({
        title: 'Extensions/ExtensionSlot',
        component: ExtensionSlot,
        tags: ['autodocs']
    });
</script>

<Story
    name="Default Content"
    args={{ name: 'sample.details.breadcrumb', props: { sampleId: 'sample-1' } }}
>
    Shown when nothing is registered for the slot.
</Story>
