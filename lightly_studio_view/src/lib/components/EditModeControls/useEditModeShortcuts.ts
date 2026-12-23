import { get } from 'svelte/store';
import { useSettings } from '#lib/hooks/index.ts';
import { hasMinimumRole } from '#lib/hooks/useAuth/hasMinimumRole.ts';
import useAuth from '#lib/hooks/useAuth/useAuth.ts';
import { getHistoryShortcut, isInputElement } from '#lib/utils/index.ts';
import { useEditModeControls } from './useEditModeControls';

/** Edit, undo and redo shortcuts. Only one mounted component may listen, or a key acts twice. */
export function useEditModeShortcuts(getCollectionId: () => string) {
    const { user } = useAuth();
    const { settingsStore } = useSettings();
    const { isEditingMode, setEditMode, undo, redo } = useEditModeControls(getCollectionId);
    const canEdit = hasMinimumRole(user?.role, 'labeler');

    const handleKeyDown = (event: KeyboardEvent) => {
        if (isInputElement(event.target) || !canEdit) return;

        const historyShortcut = getHistoryShortcut(event);
        if (event.key === get(settingsStore).key_toggle_edit_mode) {
            setEditMode(!get(isEditingMode), 'keyboard_shortcut');
        } else if (historyShortcut === 'undo') {
            event.preventDefault();
            void undo('keyboard_shortcut');
        } else if (historyShortcut === 'redo' && get(isEditingMode)) {
            // Redo applies an edit again, so it runs only while the Redo button shows.
            event.preventDefault();
            void redo('keyboard_shortcut');
        }
    };

    return { handleKeyDown };
}
