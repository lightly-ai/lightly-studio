<script module lang="ts">
    import type { Readable } from 'svelte/store';
    import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
    import type { MaskEditStore } from '#lib/services/maskEditStore/index.ts';

    /** The mask edit store that the last mounted probe got by context, and the annotations it got. */
    export const probedStore: {
        current: Readable<MaskEditStore> | undefined;
        annotations: () => AnnotationView[];
    } = {
        current: undefined,
        annotations: () => []
    };
</script>

<script lang="ts">
    import { useMaskEditStore } from '#lib/contexts/maskEditStore.ts';

    interface Props {
        sample: { annotations: AnnotationView[] };
    }

    const { sample }: Props = $props();

    probedStore.current = useMaskEditStore();
    probedStore.annotations = () => sample.annotations;
</script>
