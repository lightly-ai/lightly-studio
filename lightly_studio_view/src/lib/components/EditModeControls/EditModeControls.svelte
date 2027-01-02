<script lang="ts">
    import Check from '@lucide/svelte/icons/check';
    import LoaderCircle from '@lucide/svelte/icons/loader-circle';
    import Pencil from '@lucide/svelte/icons/pencil';
    import Redo2 from '@lucide/svelte/icons/redo-2';
    import Undo2 from '@lucide/svelte/icons/undo-2';
    import { Button } from '#lib/components/index.ts';
    import { EDIT_LOCKED_REASON, useEditModeControls } from './useEditModeControls';

    /** Inputs for the undo and edit-mode buttons. */
    interface Props {
        /** Collection reported with the edit analytics events. */
        collectionId: string;
        /** Prefix of the button test ids, unique for each place that shows the buttons. */
        testIdPrefix: string;
    }

    let { collectionId, testIdPrefix }: Props = $props();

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

    const isUndoing = $derived($runningStep === 'undo');
    const isRedoing = $derived($runningStep === 'redo');
</script>

{#if $isEditingMode}
    <Button
        icon={isUndoing ? LoaderCircle : Undo2}
        iconClass={isUndoing ? 'animate-spin' : undefined}
        buttonProps={{
            onclick: () => undo('click'),
            disabled: $isBusy || $reversibleActions.length === 0,
            'aria-busy': isUndoing,
            title: $reversibleActions[0]
                ? `Undo: ${$reversibleActions[0].description}`
                : 'No action to undo',
            'data-testid': `${testIdPrefix}-reverse-action-button`,
            class: 'nav-button'
        }}
    >
        Undo
    </Button>
    <Button
        icon={isRedoing ? LoaderCircle : Redo2}
        iconClass={isRedoing ? 'animate-spin' : undefined}
        buttonProps={{
            onclick: () => redo('click'),
            disabled: $isBusy || $redoableActions.length === 0,
            'aria-busy': isRedoing,
            title: $redoableActions[0]
                ? `Redo: ${$redoableActions[0].description}`
                : 'No action to redo',
            'data-testid': `${testIdPrefix}-redo-button`,
            class: 'nav-button'
        }}
    >
        Redo
    </Button>
    <Button
        icon={Check}
        buttonProps={{
            onclick: () => setEditMode(false, 'click'),
            title: 'Finish Editing',
            'data-testid': `${testIdPrefix}-editing-mode-button`,
            class: 'nav-button'
        }}
    >
        Finish Editing
    </Button>
{:else}
    <Button
        icon={Pencil}
        disabledReason={$isEditLocked ? EDIT_LOCKED_REASON : undefined}
        buttonProps={{
            onclick: () => setEditMode(true, 'click'),
            // The reason tooltip replaces the native title while locked.
            title: $isEditLocked ? undefined : 'Edit annotations',
            'data-testid': `${testIdPrefix}-editing-mode-button`,
            class: 'nav-button'
        }}
    >
        Edit annotations
    </Button>
{/if}
