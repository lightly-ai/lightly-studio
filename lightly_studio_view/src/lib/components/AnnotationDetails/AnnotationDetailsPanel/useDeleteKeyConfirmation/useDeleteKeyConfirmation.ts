import { tick } from 'svelte';
import { useGlobalStorage } from '#lib/hooks/index.ts';
import { isDeleteKey, isOverlayTarget, isTextInputTarget } from '#lib/utils/index.ts';

interface UseDeleteKeyConfirmationParams {
    getIsEditingMode: () => boolean;
    openDeleteConfirmation: () => void;
}

interface UseDeleteKeyConfirmationReturn {
    /** Delete or Backspace opens the confirmation, unless an earlier handler used the key. */
    handleKeyDown: (event: KeyboardEvent) => Promise<void>;
}

/** Call it during component init. */
export function useDeleteKeyConfirmation({
    getIsEditingMode,
    openDeleteConfirmation
}: UseDeleteKeyConfirmationParams): UseDeleteKeyConfirmationReturn {
    const { openSampleDetailsSidePanel } = useGlobalStorage();

    const handleKeyDown = async (event: KeyboardEvent) => {
        if (event.defaultPrevented) return;
        if (isTextInputTarget(event.target) || isOverlayTarget(event.target)) return;
        if (!isDeleteKey(event) || !getIsEditingMode()) return;

        event.preventDefault();
        openSampleDetailsSidePanel();
        // The popover anchors to its trigger, so the trigger must be laid out first.
        await tick();
        openDeleteConfirmation();
    };

    return { handleKeyDown };
}
