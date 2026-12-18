<script module lang="ts">
    import type { AnnotationsCache } from '$lib/services/maskEditStore';

    /** The annotations cache that the last mounted probe got. */
    export const probedCache: { current: AnnotationsCache | undefined } = { current: undefined };
</script>

<script lang="ts">
    let { annotationsCache }: { annotationsCache: AnnotationsCache } = $props();

    $effect.pre(() => {
        probedCache.current = annotationsCache;
    });
</script>
