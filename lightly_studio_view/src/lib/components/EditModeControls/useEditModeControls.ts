import { derived, get, writable } from 'svelte/store';
import { toast } from 'svelte-sonner';
import { useGlobalStorage } from '$lib/hooks/useGlobalStorage';
import { usePostHog } from '$lib/hooks/usePostHog';

export type EditModeTrigger = 'click' | 'keyboard_shortcut';
export type HistoryStep = 'undo' | 'redo';

// Both headers undo and redo through the same history.
// An undo or a redo stays in the history until it is complete, so the next one must wait.
const runningStep = writable<HistoryStep | null>(null);
const isBusy = derived(runningStep, (step) => step !== null);

/** Starts and finishes editing, and undoes and redoes edits. */
export function useEditModeControls(getCollectionId: () => string) {
    const {
        isEditingMode,
        setIsEditingMode,
        reversibleActions,
        redoableActions,
        undo: undoLatestAction,
        redo: redoLatestAction
    } = useGlobalStorage();
    const { trackEvent } = usePostHog();

    const setEditMode = (active: boolean, triggeredBy: EditModeTrigger) => {
        if (active) {
            trackEvent('edit_mode_started', {
                collection_id: getCollectionId(),
                triggered_by: triggeredBy
            });
        }
        setIsEditingMode(active);
    };

    const runHistoryStep = async (
        stepName: HistoryStep,
        step: () => Promise<void>,
        eventName: 'edit_undo' | 'edit_redo',
        errorMessage: string,
        triggeredBy: EditModeTrigger
    ) => {
        // Read before the step: the user can switch collections while it runs.
        const collectionId = getCollectionId();
        runningStep.set(stepName);
        try {
            await step();
            trackEvent(eventName, { collection_id: collectionId, triggered_by: triggeredBy });
        } catch {
            toast.error(errorMessage);
        } finally {
            runningStep.set(null);
        }
    };

    const undo = async (triggeredBy: EditModeTrigger) => {
        if (get(reversibleActions).length === 0 || get(isBusy)) return;
        await runHistoryStep(
            'undo',
            undoLatestAction,
            'edit_undo',
            'Failed to undo. Please try again.',
            triggeredBy
        );
    };

    const redo = async (triggeredBy: EditModeTrigger) => {
        if (get(redoableActions).length === 0 || get(isBusy)) return;
        await runHistoryStep(
            'redo',
            redoLatestAction,
            'edit_redo',
            'Failed to redo. Please try again.',
            triggeredBy
        );
    };

    return {
        isEditingMode,
        reversibleActions,
        redoableActions,
        isBusy,
        runningStep,
        setEditMode,
        undo,
        redo
    };
}
