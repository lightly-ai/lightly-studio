import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
import { useClassifierState } from '#lib/hooks/useClassifiers/useClassifierState.ts';
import { useSessionStorage } from '#lib/hooks/useSessionStorage/useSessionStorage.ts';
import { useCreateClassifiersPanel } from '#lib/hooks/useClassifiers/useCreateClassifiersPanel.ts';
import { useRefineClassifiersPanel } from '#lib/hooks/useClassifiers/useRefineClassifiersPanel.ts';

/**
 * Helper function to handle cleanup when closing create classifier dialog
 */
export function handleCreateClassifierClose() {
    const { clearClassifierSamples, clearClassifierSelectedSamples } = useClassifierState();
    const { closeCreateClassifiersPanel } = useCreateClassifiersPanel();

    // Clear all classifier-related state
    clearClassifierSamples();
    clearClassifierSelectedSamples();

    // Close dialog
    closeCreateClassifiersPanel();
}

/**
 * Helper function to handle cleanup when closing refine classifier dialog
 */
export function handleRefineClassifierClose(collectionId: string) {
    const { clearClassifierSelectedSamples } = useClassifierState();
    const { clearSelectedSamples } = useGlobalStorage();
    const { closeRefineClassifiersPanel } = useRefineClassifiersPanel();
    const showTrainingSamplesToggle = useSessionStorage<boolean>(
        'refine_classifier_show_training_samples',
        false
    );

    //Clear initial selection
    clearSelectedSamples(collectionId);
    // Clear classifier selection state
    clearClassifierSelectedSamples();
    showTrainingSamplesToggle.set(false);

    // Close dialog
    closeRefineClassifiersPanel();
}
