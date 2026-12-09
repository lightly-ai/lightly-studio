<script module>
    import { defineMeta } from '@storybook/addon-svelte-csf';
    import TileFieldsMenu from './TileFieldsMenu.svelte';
    import {
        getImageTileFieldGroups,
        IMAGE_TILE_FIELD_GRID,
        MCAP_TILE_FIELD_GRID
    } from './tileFieldGroups';

    const { Story } = defineMeta({
        title: 'Components/TileFieldsMenu',
        component: TileFieldsMenu,
        tags: ['autodocs'],
        parameters: { layout: 'centered' },
        argTypes: {
            compact: { control: 'boolean' }
        }
    });

    const shortImageGrid = {
        ...IMAGE_TILE_FIELD_GRID,
        groups: getImageTileFieldGroups({
            tags: [{ tag_id: 't1', name: 'train' }],
            collectionIdToName: {},
            metadataKeys: []
        })
    };

    // Enough rows to show the search.
    const longImageGrid = {
        ...IMAGE_TILE_FIELD_GRID,
        groups: getImageTileFieldGroups({
            tags: ['train', 'val', 'reviewed'].map((name) => ({ tag_id: name, name })),
            collectionIdToName: { s1: 'model_v1' },
            metadataKeys: ['camera', 'weather', 'camera_calibration_intrinsics_original_width']
        })
    };
</script>

<Story
    name="ShortList"
    args={{ collectionId: 'story-short', grid: shortImageGrid, compact: false }}
/>

<Story
    name="LongListWithSearch"
    args={{ collectionId: 'story-long', grid: longImageGrid, compact: false }}
/>

<Story
    name="Compact"
    args={{ collectionId: 'story-compact', grid: longImageGrid, compact: true }}
/>

<Story
    name="Mcap"
    args={{ collectionId: 'story-mcap', grid: MCAP_TILE_FIELD_GRID, compact: false }}
/>
