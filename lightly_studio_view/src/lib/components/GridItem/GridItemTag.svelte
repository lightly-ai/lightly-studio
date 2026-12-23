<script lang="ts">
    import { hasMinimumRole } from '#lib/hooks/useAuth/hasMinimumRole.ts';
    import useAuth from '#lib/hooks/useAuth/useAuth.ts';
    import SelectableBox from '../SelectableBox/SelectableBox.svelte';

    let { isSelected = false }: { isSelected?: boolean } = $props();

    const { user } = useAuth();

    const shouldRenderTag = $derived(hasMinimumRole(user?.role, 'labeler'));
</script>

{#if shouldRenderTag}
    <div
        class="pointer-events-none absolute right-2 top-1.5 z-10"
        data-testid="grid-item-tag"
        inert
    >
        <SelectableBox onSelect={() => undefined} {isSelected} />
    </div>
{/if}
