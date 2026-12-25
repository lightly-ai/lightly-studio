<script lang="ts">
    import { Button } from '#lib/components/index.ts';
    import { Tooltip } from '#lib/components/ui/tooltip/index.ts';
    import {
        EDIT_LOCKED_REASON,
        useEditModeControls,
        useEditModeShortcuts
    } from '#lib/components/EditModeControls/index.ts';
    import { useOperatorsDialog } from '#lib/hooks/index.ts';
    import { useSettingsDialog } from '#lib/hooks/useSettingsDialog/useSettingsDialog.ts';
    import useAuth from '#lib/hooks/useAuth/useAuth.ts';
    import { hasMinimumRole } from '#lib/hooks/useAuth/hasMinimumRole.ts';
    import Check from '@lucide/svelte/icons/check';
    import Download from '@lucide/svelte/icons/download';
    import Pencil from '@lucide/svelte/icons/pencil';
    import Puzzle from '@lucide/svelte/icons/puzzle';
    import Redo2 from '@lucide/svelte/icons/redo-2';
    import Settings from '@lucide/svelte/icons/settings';
    import Undo2 from '@lucide/svelte/icons/undo-2';

    interface Props {
        collectionId: string;
        /** Opens the export of this screen. Without it, the Export button does not show. */
        onExport?: () => void;
    }

    let { collectionId, onExport }: Props = $props();

    const { openOperatorsDialog } = useOperatorsDialog();
    const { openSettingsDialog } = useSettingsDialog();
    const { user } = useAuth();
    const {
        isEditingMode,
        reversibleActions,
        redoableActions,
        isBusy,
        isEditLocked,
        runningStep,
        setEditMode,
        undo,
        redo
    } = useEditModeControls(() => collectionId);
    const { handleKeyDown } = useEditModeShortcuts(() => collectionId);

    const canEdit = $derived(hasMinimumRole(user?.role, 'labeler'));
    const isEditor = $derived(hasMinimumRole(user?.role, 'editor'));

    const undoTooltip = $derived(
        $reversibleActions[0] ? `Undo: ${$reversibleActions[0].description}` : ''
    );
    const undoDisabledReason = $derived(
        $reversibleActions.length === 0 ? 'No action to undo' : undefined
    );
    const redoTooltip = $derived(
        $redoableActions[0] ? `Redo: ${$redoableActions[0].description}` : ''
    );
    const redoDisabledReason = $derived(
        $redoableActions.length === 0 ? 'No action to redo' : undefined
    );
</script>

<svelte:window onkeydown={handleKeyDown} />

<div class="flex items-center gap-1">
    {#if canEdit}
        {#if $isEditingMode}
            <Tooltip content={undoTooltip} position="bottom" noTriggerRole>
                <Button
                    icon={Undo2}
                    variant="ghost"
                    ariaLabel="Undo"
                    disabledReason={undoDisabledReason}
                    isPending={$runningStep === 'undo'}
                    buttonProps={{
                        onclick: () => undo('click'),
                        disabled: $isBusy,
                        'data-testid': 'breadcrumb-undo-button',
                        class: 'h-8 px-2'
                    }}
                />
            </Tooltip>
            <Tooltip content={redoTooltip} position="bottom" noTriggerRole>
                <Button
                    icon={Redo2}
                    variant="ghost"
                    ariaLabel="Redo"
                    disabledReason={redoDisabledReason}
                    isPending={$runningStep === 'redo'}
                    buttonProps={{
                        onclick: () => redo('click'),
                        disabled: $isBusy,
                        'data-testid': 'breadcrumb-redo-button',
                        class: 'h-8 px-2'
                    }}
                />
            </Tooltip>
            <Tooltip content="Finish Editing" position="bottom" noTriggerRole>
                <Button
                    icon={Check}
                    variant="ghost"
                    ariaLabel="Finish Editing"
                    buttonProps={{
                        onclick: () => setEditMode(false, 'click'),
                        'data-testid': 'breadcrumb-finish-editing-button',
                        class: 'h-8 px-2'
                    }}
                />
            </Tooltip>
        {:else}
            <Tooltip
                content={$isEditLocked ? '' : 'Edit annotations'}
                position="bottom"
                noTriggerRole
            >
                <Button
                    icon={Pencil}
                    variant="ghost"
                    ariaLabel="Edit annotations"
                    disabledReason={$isEditLocked ? EDIT_LOCKED_REASON : undefined}
                    buttonProps={{
                        onclick: () => setEditMode(true, 'click'),
                        'data-testid': 'breadcrumb-edit-button',
                        class: 'h-8 px-2'
                    }}
                />
            </Tooltip>
        {/if}
    {/if}
    {#if isEditor}
        <Tooltip content="Plugins" position="bottom" noTriggerRole>
            <Button
                icon={Puzzle}
                variant="ghost"
                ariaLabel="Plugins"
                buttonProps={{
                    onclick: openOperatorsDialog,
                    'data-testid': 'breadcrumb-plugins-button',
                    class: 'h-8 px-2'
                }}
            />
        </Tooltip>
    {/if}
    {#if onExport}
        <Tooltip content="Export" position="bottom" noTriggerRole>
            <Button
                icon={Download}
                variant="ghost"
                ariaLabel="Export"
                buttonProps={{
                    onclick: onExport,
                    'data-testid': 'breadcrumb-export-button',
                    class: 'h-8 px-2'
                }}
            />
        </Tooltip>
    {/if}
    {#if isEditor}
        <Tooltip content="Settings" position="bottom" noTriggerRole>
            <Button
                icon={Settings}
                variant="ghost"
                ariaLabel="Settings"
                buttonProps={{
                    onclick: openSettingsDialog,
                    'data-testid': 'breadcrumb-settings-button',
                    class: 'h-8 px-2'
                }}
            />
        </Tooltip>
    {/if}
</div>
