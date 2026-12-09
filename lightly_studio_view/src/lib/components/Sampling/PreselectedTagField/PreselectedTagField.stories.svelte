<script module>
    import { defineMeta } from '@storybook/addon-svelte-csf';
    import { fn } from 'storybook/test';
    import PreselectedTagField from './PreselectedTagField.svelte';

    const { Story } = defineMeta({
        title: 'Components/Sampling/PreselectedTagField',
        component: PreselectedTagField,
        args: {
            tags: [{ tag_id: 'first', name: 'First batch' }],
            value: 'first',
            onValueChange: fn()
        }
    });
</script>

<Story name="No tag selected" args={{ value: undefined }} />
<Story name="Checking tag" args={{ status: 'loading' }} />
<Story name="Available samples" args={{ status: 'eligible', available: 38 }} />
<Story name="Outside current filters" args={{ status: 'ineligible' }} />
<Story name="Count unavailable" args={{ status: 'error' }} />
