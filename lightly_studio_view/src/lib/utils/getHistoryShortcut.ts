export type HistoryShortcut = 'undo' | 'redo';

const isUndoRedoModifier = (event: KeyboardEvent): boolean => event.ctrlKey || event.metaKey;

/**
 * Maps a key press to an undo or redo shortcut, or null for any other key press.
 *
 * Ctrl or Cmd with Z undoes, and with Shift also redoes. Ctrl with Y redoes. Cmd with Y does
 * nothing. The caller ignores the key press while the user types in an input.
 */
export const getHistoryShortcut = (event: KeyboardEvent): HistoryShortcut | null => {
    const key = event.key.toLowerCase();

    if (key === 'z' && isUndoRedoModifier(event)) {
        return event.shiftKey ? 'redo' : 'undo';
    }

    if (key === 'y' && event.ctrlKey && !event.shiftKey) {
        return 'redo';
    }

    return null;
};
