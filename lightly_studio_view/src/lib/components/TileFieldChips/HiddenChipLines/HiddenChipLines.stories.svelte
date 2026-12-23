<script module lang="ts">
    import { defineMeta } from '@storybook/addon-svelte-csf';
    import HiddenChipLines from './HiddenChipLines.svelte';

    const { Story } = defineMeta({
        title: 'Components/TileFieldChips/HiddenChipLines',
        component: HiddenChipLines,
        tags: ['autodocs']
    });
</script>

<Story
    name="MixedKinds"
    args={{
        chips: [
            { kind: 'class', group: 'Classes', text: 'car 3' },
            { kind: 'class', group: 'Classes', text: 'person 2' },
            { kind: 'source', group: 'model_v1', text: 'truck' },
            { kind: 'tag', group: 'Tags', text: 'train' },
            { kind: 'tag', group: 'Tags', text: 'reviewed' },
            { kind: 'metadata', group: 'camera', text: 'front_left' }
        ]
    }}
/>

<Story
    name="MetadataKeyNamedLikeTagGroup"
    args={{
        chips: [
            { kind: 'tag', group: 'Tags', text: 'train' },
            { kind: 'metadata', group: 'Tags', text: 'outdoor' }
        ]
    }}
/>

<Story
    name="LongMetadataKeys"
    args={{
        chips: [
            {
                kind: 'metadata',
                group: 'camera_calibration_intrinsics_original_width',
                text: '1920'
            },
            {
                kind: 'metadata',
                group: 'camera_calibration_intrinsics_original_height',
                text: '1080'
            }
        ]
    }}
/>
