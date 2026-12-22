<script lang="ts">
    import CheckCheck from '@lucide/svelte/icons/check-check';
    import X from '@lucide/svelte/icons/x';
    import { FilterActionButton } from '#lib/components/FilterActionButton/index.ts';

    interface Props {
        onSelectAll: () => void;
        onClear: () => void;
    }

    const { onSelectAll, onClear }: Props = $props();
</script>

<div class="flex flex-wrap items-center gap-1.5">
    <FilterActionButton label="Select all" icon={CheckCheck} onclick={onSelectAll} />
    <FilterActionButton label="Clear" icon={X} onclick={onClear} />
</div>
