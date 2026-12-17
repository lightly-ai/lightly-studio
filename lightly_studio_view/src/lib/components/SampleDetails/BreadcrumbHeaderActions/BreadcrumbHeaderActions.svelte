<script lang="ts">
    import { Button } from '$lib/components';
    import { Tooltip } from '$lib/components/ui/tooltip';
    import { EDIT_LOCKED_REASON, useEditModeControls } from '$lib/components/EditModeControls';
    import { useOperatorsDialog, useSettings } from '$lib/hooks';
    import { useGlobalStorage } from '$lib/hooks/useGlobalStorage';
    import { useSettingsDialog } from '$lib/hooks/useSettingsDialog/useSettingsDialog';
    import useAuth from '$lib/hooks/useAuth/useAuth';
    import { hasMinimumRole } from '$lib/hooks/useAuth/hasMinimumRole';
    import { getHistoryShortcut, isInputElement } from '$lib/utils';
    import { useWorkflowFileContext } from '$lib/contexts/WorkflowFile.svelte';
    import Check from '@lucide/svelte/icons/check';
    import Pencil from '@lucide/svelte/icons/pencil';
    import Puzzle from '@lucide/svelte/icons/puzzle';
    import Redo2 from '@lucide/svelte/icons/redo-2';
    import Settings from '@lucide/svelte/icons/settings';
    import Undo2 from '@lucide/svelte/icons/undo-2';
    import { get } from 'svelte/store';

    interface Props {
        collectionId: string;
    }

    let { collectionId }: Props = $props();

    const { openOperatorsDialog } = useOperatorsDialog();
    const { openSettingsDialog } = useSettingsDialog();
    const { settingsStore } = useSettings();
    const { user } = useAuth();
    const { setIsEditingMode } = useGlobalStorage();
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

    const workflow = useWorkflowFileContext();
    const hasEditRole = $derived(hasMinimumRole(user?.role, 'labeler'));
    // In a workflow batch, only the person whose turn it is may edit the file.
    const canEdit = $derived(hasEditRole && (workflow?.canEdit ?? true));

    const readOnlyLabel = 'Read-only: you can’t edit this file now';

    // Leave edit mode once the batch file turns out to be locked, not while it loads.
    $effect(() => {
        if (workflow?.locked && $isEditingMode) setIsEditingMode(false);
    });
    const isEditor = $derived(hasMinimumRole(user?.role, 'editor'));

    const handleKeyDown = (event: KeyboardEvent) => {
        if (isInputElement(event.target)) return;
        if (!canEdit) return;

        const historyShortcut = getHistoryShortcut(event);
        if (event.key === get(settingsStore).key_toggle_edit_mode) {
            setEditMode(!$isEditingMode, 'keyboard_shortcut');
        } else if (historyShortcut === 'undo') {
            event.preventDefault();
            void undo('keyboard_shortcut');
        } else if (historyShortcut === 'redo' && $isEditingMode) {
            // Redo applies an edit again, so it runs only while the Redo button shows.
            event.preventDefault();
            void redo('keyboard_shortcut');
        }
    };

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
    {:else if hasEditRole}
        <Tooltip content={readOnlyLabel} position="bottom" triggerTabIndex={0}>
            <Button
                icon={Pencil}
                variant="ghost"
                ariaLabel={readOnlyLabel}
                buttonProps={{
                    disabled: true,
                    'data-testid': 'breadcrumb-edit-button',
                    class: 'h-8 px-2'
                }}
            />
        </Tooltip>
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
