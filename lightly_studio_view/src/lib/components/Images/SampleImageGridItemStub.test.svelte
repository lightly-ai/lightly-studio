<script lang="ts">
    interface Props {
        displayTextOnImage?: string;
        tileFields: string[];
        [key: string]: unknown;
    }

    let { displayTextOnImage, tileFields }: Props = $props();
</script>

<div
    data-testid="mock-sample-image-grid-item"
    data-display-text={displayTextOnImage}
    data-tile-fields={tileFields.join(',')}
></div>
