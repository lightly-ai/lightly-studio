<script lang="ts">
    import { useNamedFilters } from '#lib/hooks/index.ts';
    import ExtensionSlot from '../ExtensionSlot/ExtensionSlot.svelte';

    interface Props {
        collectionId: string;
        isMcapSequences: boolean;
    }

    const { collectionId, isMcapSequences }: Props = $props();

    const { namedFilters, setNamedFilter } = $derived(
        useNamedFilters({ collectionId, isMcapSequences })
    );
</script>

<!-- No wrapper element: the panel must get no extra gap when nothing is registered. -->
<ExtensionSlot
    name="grid.filter-panel"
    props={{ collectionId, namedFilters: $namedFilters, setNamedFilter }}
/>
