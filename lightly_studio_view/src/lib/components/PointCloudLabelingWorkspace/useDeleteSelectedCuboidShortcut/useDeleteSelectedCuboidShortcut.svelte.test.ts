import { flushSync } from 'svelte';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { toast } from 'svelte-sonner';
import { useDeleteSelectedCuboidShortcut } from './useDeleteSelectedCuboidShortcut.svelte';

vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn(), info: vi.fn() } }));

const disposers: (() => void)[] = [];
afterEach(() => {
    disposers.splice(0).forEach((dispose) => dispose());
    document.body.replaceChildren();
});

function setup({
    selectedCuboidId = 'cuboid-1' as string | null,
    isEditingMode = true,
    isTickStale = false,
    lockedCuboidId = null as string | null,
    deleteCuboid = vi.fn().mockResolvedValue(undefined)
} = {}) {
    disposers.push(
        $effect.root(() => {
            useDeleteSelectedCuboidShortcut({
                getSelectedCuboidId: () => selectedCuboidId,
                getIsEditingMode: () => isEditingMode,
                getIsTickStale: () => isTickStale,
                getIsLocked: (id) => id === lockedCuboidId,
                deleteCuboid
            });
        })
    );
    flushSync();
    return { deleteCuboid, select: (id: string) => (selectedCuboidId = id) };
}

function pressKey(key: string, target: EventTarget = window, init: KeyboardEventInit = {}) {
    const event = new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true, ...init });
    target.dispatchEvent(event);
    return event;
}

describe('useDeleteSelectedCuboidShortcut', () => {
    it('deletes the selected cuboid with Delete and Backspace', () => {
        const { deleteCuboid } = setup();

        const deleteEvent = pressKey('Delete');
        pressKey('Backspace');

        expect(deleteCuboid.mock.calls).toEqual([['cuboid-1'], ['cuboid-1']]);
        expect(deleteEvent.defaultPrevented).toBe(true);
    });

    it('shows an error when the refresh after the delete fails', async () => {
        setup({ deleteCuboid: vi.fn().mockRejectedValue(new Error('refresh failed')) });

        pressKey('Delete');
        await vi.waitFor(() => expect(toast.error).toHaveBeenCalled());
    });

    it('does nothing outside edit mode', () => {
        const { deleteCuboid } = setup({ isEditingMode: false });

        pressKey('Delete');

        expect(deleteCuboid).not.toHaveBeenCalled();
    });

    it('does nothing while the next tick loads', () => {
        const { deleteCuboid } = setup({ isTickStale: true });

        pressKey('Delete');

        expect(deleteCuboid).not.toHaveBeenCalled();
    });

    it('does not delete a locked cuboid and says why', () => {
        const { deleteCuboid } = setup({ lockedCuboidId: 'cuboid-1' });

        const event = pressKey('Delete');

        expect(deleteCuboid).not.toHaveBeenCalled();
        expect(event.defaultPrevented).toBe(true);
        expect(toast.info).toHaveBeenCalledWith(
            'This annotation is locked. Unlock it to delete it.'
        );
    });

    it('checks the lock of the cuboid that is selected at the key press', () => {
        const { deleteCuboid, select } = setup({ lockedCuboidId: 'cuboid-2' });

        select('cuboid-2');
        pressKey('Delete');

        expect(deleteCuboid).not.toHaveBeenCalled();
    });

    it('does nothing without a selected cuboid', () => {
        const { deleteCuboid } = setup({ selectedCuboidId: null });

        const event = pressKey('Delete');

        expect(deleteCuboid).not.toHaveBeenCalled();
        expect(event.defaultPrevented).toBe(false);
    });

    it('does nothing while typing in an input or with a modifier key', () => {
        const { deleteCuboid } = setup();
        const input = document.createElement('input');
        document.body.append(input);

        pressKey('Backspace', input);
        pressKey('Backspace', window, { metaKey: true });
        pressKey('Delete', window, { repeat: true });

        expect(deleteCuboid).not.toHaveBeenCalled();
    });

    it.each(['role', 'data-ignore-shortcuts'])(
        'does nothing inside a dialog or a notice: %s',
        (attribute) => {
            const { deleteCuboid } = setup();
            const region = document.createElement('div');
            region.setAttribute(attribute, attribute === 'role' ? 'dialog' : '');
            const button = document.createElement('button');
            region.append(button);
            document.body.append(region);

            pressKey('Delete', button);

            expect(deleteCuboid).not.toHaveBeenCalled();
        }
    );
});
