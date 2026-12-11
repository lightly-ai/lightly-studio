<script lang="ts">
    interface Props {
        displayTextOnImage?: string;
        tileFields: string[];
        objectFit?: string;
        tileWidth?: number;
        tileHeight?: number;
        [key: string]: unknown;
    }

    let { displayTextOnImage, tileFields, objectFit, tileWidth, tileHeight }: Props = $props();
</script>

<div
    data-testid="mock-sample-image-grid-item"
    data-display-text={displayTextOnImage}
    data-tile-fields={tileFields.join(',')}
    data-object-fit={objectFit}
    data-size="{tileWidth}x{tileHeight}"
></div>
