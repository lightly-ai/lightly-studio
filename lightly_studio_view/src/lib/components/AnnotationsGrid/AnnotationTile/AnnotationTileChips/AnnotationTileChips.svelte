<script lang="ts">
    import { getAnnotationTileChips, TileFieldChips } from '$lib/components/TileFieldChips';
    import { useCustomLabelColors } from '$lib/hooks/useCustomLabelColors';
    import type { TileFieldId } from '$lib/utils';

    interface Props {
        className: string;
        /** Ids of the fields shown as chips. */
        tileFields: TileFieldId[];
        width: number;
        /** A value badge in the bottom-right corner narrows the row. */
        hasRightOverlay: boolean;
    }

    const { className, tileFields, width, hasRightOverlay }: Props = $props();

    const { customLabelColorsStore } = useCustomLabelColors();
    const chips = $derived(
        getAnnotationTileChips({
            fields: tileFields,
            className,
            customColors: $customLabelColorsStore
        })
    );
</script>

<TileFieldChips {chips} tileWidth={width} {hasRightOverlay} />
