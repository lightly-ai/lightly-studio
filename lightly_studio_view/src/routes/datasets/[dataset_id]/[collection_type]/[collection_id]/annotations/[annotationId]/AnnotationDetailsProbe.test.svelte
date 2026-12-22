<script lang="ts">
    import { onDestroy } from 'svelte';
    import type { AnnotationDetailsWithPayloadView } from '#lib/api/lightly_studio_local/index.ts';

    interface Props {
        annotationDetails: AnnotationDetailsWithPayloadView;
        refetch: () => void;
    }

    const { annotationDetails, refetch }: Props = $props();

    // Reads a page value during teardown, as the cleanups of the real component do.
    onDestroy(() => void refetch);
</script>

{annotationDetails.annotation.sample_id}
