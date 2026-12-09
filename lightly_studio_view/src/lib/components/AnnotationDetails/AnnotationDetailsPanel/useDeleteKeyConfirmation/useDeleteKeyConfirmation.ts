import { tick } from 'svelte';
import { useGlobalStorage } from '$lib/hooks/useGlobalStorage';
import { isDeleteKey, isOverlayTarget, isTextInputTarget } from '$lib/utils';

interface UseDeleteKeyConfirmationParams {
    getIsEditingMode: () => boolean;
    /** Opens the delete confirmation. */
    open: () => void;
}

interface UseDeleteKeyConfirmationReturn {
    /** Delete or Backspace opens the confirmation, unless an earlier handler used the key. */
    handleKeyDown: (event: KeyboardEvent) => Promise<void>;
}

/** Call it during component init. */
export function useDeleteKeyConfirmation({
    getIsEditingMode,
    open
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
        open();
    };

    return { handleKeyDown };
}
