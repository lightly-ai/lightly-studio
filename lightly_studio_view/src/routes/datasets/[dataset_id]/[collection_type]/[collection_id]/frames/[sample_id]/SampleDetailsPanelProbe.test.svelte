<script module lang="ts">
    import type { AnnotationsCache } from '#lib/services/maskEditStore/index.ts';

    /** The annotations cache that the last mounted probe got. */
    export const probedCache: { current: AnnotationsCache | undefined } = { current: undefined };
</script>

<script lang="ts">
    import type { Snippet } from 'svelte';

    let {
        annotationsCache,
        sidePanelHeader
    }: { annotationsCache: AnnotationsCache; sidePanelHeader?: Snippet } = $props();

    $effect.pre(() => {
        probedCache.current = annotationsCache;
    });
</script>

{@render sidePanelHeader?.()}
