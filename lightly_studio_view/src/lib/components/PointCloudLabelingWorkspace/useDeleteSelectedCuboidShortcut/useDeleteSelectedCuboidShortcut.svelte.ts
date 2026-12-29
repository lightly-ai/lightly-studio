import { toast } from 'svelte-sonner';
import { isOverlayTarget, isTextInputTarget } from '#lib/utils/index.ts';

const DELETE_KEYS = new Set(['Delete', 'Backspace']);

interface Params {
    getSelectedCuboidId: () => string | null;
    getIsEditingMode: () => boolean;
    /** While the next tick loads, the selection can still point at a cuboid of the last tick. */
    getIsTickStale: () => boolean;
    getIsLocked: (cuboidId: string) => boolean;
    deleteCuboid: (cuboidId: string) => Promise<void>;
}

/** Deletes the selected cuboid on Delete or Backspace while the workspace is in edit mode. */
export function useDeleteSelectedCuboidShortcut({
    getSelectedCuboidId,
    getIsEditingMode,
    getIsTickStale,
    getIsLocked,
    deleteCuboid
}: Params): void {
    function onKeyDown(event: KeyboardEvent): void {
        if (!isDeleteShortcut(event)) return;
        const selectedCuboidId = getSelectedCuboidId();
        if (!getIsEditingMode() || getIsTickStale() || !selectedCuboidId) return;
        event.preventDefault();
        if (getIsLocked(selectedCuboidId)) {
            toast.info('This annotation is locked. Unlock it to delete it.');
            return;
        }
        // The delete rejects only when the refresh after a successful delete fails.
        deleteCuboid(selectedCuboidId).catch(() => {
            toast.error('The cuboid is deleted, but the workspace did not refresh.');
        });
    }

    $effect(() => {
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    });
}

function isDeleteShortcut(event: KeyboardEvent): boolean {
    if (!DELETE_KEYS.has(event.key) || event.repeat) return false;
    if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return false;
    return !isTextInputTarget(event.target) && !isOverlayTarget(event.target);
}
