import { get } from 'svelte/store';
import { onNavigate } from '$app/navigation';
import { useEditLock, useGlobalStorage } from '#lib/hooks/index.ts';

/**
 * Ends edit mode when the user goes from a sample that is `locked` or `pending` to another screen,
 * such as the grid. Without it, edit mode resumes there, because the lock opens when its sample
 * closes.
 */
export function useEndEditModeWhenLeavingUneditableSample(): void {
    const { isEditLocked } = useEditLock();
    const { setIsEditingMode } = useGlobalStorage();

    onNavigate(({ from, to }) => {
        const isLeavingScreen = from?.route.id !== to?.route.id;
        if (isLeavingScreen && get(isEditLocked)) setIsEditingMode(false);
    });
}
