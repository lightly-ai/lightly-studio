<script lang="ts">
    interface Props {
        objectFit: string;
        tileWidth: number;
        tileHeight: number;
        displayTextOnImage: string | undefined;
        [key: string]: unknown;
    }

    let { objectFit, tileWidth, tileHeight, displayTextOnImage }: Props = $props();
</script>

<span data-testid="images-tile" data-object-fit={objectFit} data-size="{tileWidth}x{tileHeight}">
    {displayTextOnImage}
</span>
