<script module lang="ts">
    import type { Readable } from 'svelte/store';
    import type { MaskEditStore } from '$lib/services/maskEditStore';

    /** The mask edit store that the last mounted probe got by context. */
    export const probedStore: { current: Readable<MaskEditStore> | undefined } = {
        current: undefined
    };
</script>

<script lang="ts">
    import { useMaskEditStore } from '$lib/contexts/maskEditStore';

    probedStore.current = useMaskEditStore();
</script>
