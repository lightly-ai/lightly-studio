<script module lang="ts">
    import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';

    /** The annotations that the last mounted side panel got. */
    export const probedSidePanel: { annotations: () => AnnotationView[] | undefined } = {
        annotations: () => undefined
    };
</script>

<script lang="ts">
    interface Props {
        sample: { annotations?: AnnotationView[] };
    }

    const { sample }: Props = $props();

    probedSidePanel.annotations = () => sample.annotations;
</script>
