<script module lang="ts">
    import type { AnnotationView } from '$lib/api/lightly_studio_local';

    /** The annotations that the last mounted side panel got. */
    export const probedSidePanel: { annotations: () => AnnotationView[] | undefined } = {
        annotations: () => undefined
    };
</script>

<script lang="ts">
    const { sample }: { sample: { annotations?: AnnotationView[] } } = $props();

    probedSidePanel.annotations = () => sample.annotations;
</script>
