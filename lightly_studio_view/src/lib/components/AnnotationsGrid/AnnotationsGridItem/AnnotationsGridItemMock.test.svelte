<script lang="ts">
    import type { AnnotationWithPayloadView } from '#lib/api/lightly_studio_local/index.ts';

    interface Props {
        annotation: AnnotationWithPayloadView;
        selected?: boolean;
        showLabel?: boolean;
    }

    let { annotation, selected = false, showLabel = false }: Props = $props();
</script>

<div
    data-testid="mock-annotations-grid-item"
    data-annotation-id={annotation.annotation.sample_id}
    data-selected={selected}
    data-show-label={showLabel}
></div>
