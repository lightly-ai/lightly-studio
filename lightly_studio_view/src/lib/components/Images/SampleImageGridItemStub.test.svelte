<script lang="ts">
    interface Props {
        tileFields: string[];
        [key: string]: unknown;
    }

    let { tileFields }: Props = $props();
</script>

<div data-testid="mock-sample-image-grid-item" data-tile-fields={tileFields.join(',')}></div>
