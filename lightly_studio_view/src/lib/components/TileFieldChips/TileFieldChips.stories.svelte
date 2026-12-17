<script module lang="ts">
    import { defineMeta } from '@storybook/addon-svelte-csf';
    import type { ComponentProps } from 'svelte';
    import TileFieldChips from './TileFieldChips.svelte';
    import type { TileChip } from './getTileChips';

    const TILE_WIDTH_PX = 300;
    // Below the width where the chips switch to the small size.
    const NARROW_TILE_WIDTH_PX = 160;
    const TILE_HEIGHT_PX = 200;

    const { Story } = defineMeta({
        title: 'Components/TileFieldChips',
        component: TileFieldChips,
        tags: ['autodocs']
    });

    const metadataChip = (key: string, text: string): TileChip => ({
        id: key,
        kind: 'metadata',
        label: key,
        text,
        group: key
    });

    const ALL_KINDS: TileChip[] = [
        { id: 'c1', kind: 'class', text: 'car 3', group: 'Classes', color: '#2563eb' },
        { id: 's1', kind: 'source', label: 'yolo', text: 'truck', group: 'yolo', color: '#f59e0b' },
        { id: 't1', kind: 'tag', text: 'train', group: 'Tags', color: '#22c55e' },
        metadataChip('camera', 'front_left')
    ];

    const OVERFLOWING: TileChip[] = [
        ...ALL_KINDS,
        { id: 't2', kind: 'tag', text: 'reviewed', group: 'Tags', color: '#a855f7' },
        metadataChip('weather', 'rain'),
        metadataChip('camera_calibration_intrinsics_original_width', '1920'),
        metadataChip('camera_calibration_intrinsics_original_height', '1080')
    ];
</script>

{#snippet tile(args: ComponentProps<typeof TileFieldChips>)}
    <div
        class="relative rounded-md bg-muted"
        style:width="{args.tileWidth}px"
        style:height="{TILE_HEIGHT_PX}px"
    >
        <TileFieldChips {...args} />
    </div>
{/snippet}

<Story name="AllKinds" args={{ chips: ALL_KINDS, tileWidth: TILE_WIDTH_PX }} template={tile} />

<Story name="Overflow" args={{ chips: OVERFLOWING, tileWidth: TILE_WIDTH_PX }} template={tile} />

<Story
    name="NarrowTile"
    args={{ chips: OVERFLOWING, tileWidth: NARROW_TILE_WIDTH_PX }}
    template={tile}
/>

<Story
    name="WithOverlays"
    args={{
        chips: OVERFLOWING,
        tileWidth: TILE_WIDTH_PX,
        hasBottomOverlay: true,
        hasRightOverlay: true
    }}
    template={tile}
/>
