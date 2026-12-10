<script module>
    import { defineMeta } from '@storybook/addon-svelte-csf';
    import { fn } from 'storybook/test';
    import MinimumDistanceField from './MinimumDistanceField.svelte';

    const { Story } = defineMeta({
        title: 'Components/Sampling/MinimumDistanceField',
        component: MinimumDistanceField,
        tags: ['autodocs'],
        args: { distance: 0.2, onchange: fn() }
    });
</script>

<Story name="Default" />
<Story name="Empty" args={{ distance: NaN }} />
<Story name="Disabled" args={{ disabled: true }} />
