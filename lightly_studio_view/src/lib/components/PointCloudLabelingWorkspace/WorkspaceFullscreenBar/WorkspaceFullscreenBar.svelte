<script lang="ts">
    import { page } from '$app/state';
    import { Logo } from '#lib/components/index.ts';
    import {
        EditModeControls,
        useEditModeShortcuts
    } from '#lib/components/EditModeControls/index.ts';
    import { hasMinimumRole, useAuth } from '#lib/hooks/index.ts';

    // The workspace header hides its edit controls in fullscreen, so this bar shows them.
    const { user } = useAuth();
    const canEdit = hasMinimumRole(user?.role, 'labeler');
    const collectionId = $derived(page.params.collection_id ?? '');
    const { handleKeyDown } = useEditModeShortcuts(() => collectionId);
</script>

<svelte:window onkeydown={handleKeyDown} />

<header
    class="mb-3 flex shrink-0 items-center justify-between border-b border-border-hard bg-card px-4 py-4 pl-8 text-diffuse-foreground"
    data-testid="workspace-fullscreen-bar"
>
    <Logo />
    {#if canEdit}
        <div class="flex items-center gap-2">
            <EditModeControls {collectionId} testIdPrefix="workspace-fullscreen" />
        </div>
    {/if}
</header>
