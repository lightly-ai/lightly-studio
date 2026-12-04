<script lang="ts">
    interface Props {
        sourceId: string;
        annotationIds: string[];
    }

    let { sourceId, annotationIds }: Props = $props();
</script>

<span
    data-testid="move-source-annotations-stub"
    data-source-id={sourceId}
    data-annotation-ids={annotationIds.join(',')}
></span>
