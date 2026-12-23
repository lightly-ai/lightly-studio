import { get } from 'svelte/store';
import { onNavigate } from '$app/navigation';
import { useEditLock } from '#lib/hooks/useEditLock/useEditLock.ts';
import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';

/**
 * Ends edit mode when the user goes from a locked sample to another screen, such as the grid.
 * Without it, edit mode resumes there, because the lock opens when its sample closes. Between
 * samples of the same screen, edit mode continues. Call it during component init.
 */
export function useEndEditModeOnLeave(): void {
    const { editLock } = useEditLock();
    const { setIsEditingMode } = useGlobalStorage();

    onNavigate(({ from, to }) => {
        const isLeavingScreen = from?.route.id !== to?.route.id;
        if (isLeavingScreen && get(editLock) === 'locked') setIsEditingMode(false);
    });
}
