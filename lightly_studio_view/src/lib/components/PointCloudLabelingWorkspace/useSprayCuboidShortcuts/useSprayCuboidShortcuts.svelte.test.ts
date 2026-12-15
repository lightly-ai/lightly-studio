import { flushSync } from 'svelte';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { SprayCuboid } from '../SprayCuboid';
import { useSprayCuboidShortcuts } from './useSprayCuboidShortcuts.svelte';

const disposers: (() => void)[] = [];
afterEach(() => {
    disposers.splice(0).forEach((dispose) => dispose());
    document.body.replaceChildren();
});

function createSpray() {
    return {
        save: vi.fn().mockResolvedValue(undefined),
        clear: vi.fn(),
        stepBrushRadius: vi.fn(),
        setErasing: vi.fn()
    };
}

function setup({ isActive = true } = {}) {
    const spray = createSpray();
    // Stands in for the bubble-phase edit mode shortcut of the header.
    const headerKeyDown = vi.fn();
    window.addEventListener('keydown', headerKeyDown);
    disposers.push(() => window.removeEventListener('keydown', headerKeyDown));
    disposers.push(
        $effect.root(() => {
            useSprayCuboidShortcuts({
                getIsActive: () => isActive,
                spray: spray as unknown as SprayCuboid
            });
        })
    );
    flushSync();
    return { spray, headerKeyDown };
}

function dispatchKey(
    type: 'keydown' | 'keyup',
    key: string,
    target: EventTarget = document.body,
    init: KeyboardEventInit = {}
): KeyboardEvent {
    const event = new KeyboardEvent(type, { key, bubbles: true, cancelable: true, ...init });
    target.dispatchEvent(event);
    return event;
}

const pressKey = (key: string, target?: EventTarget, init?: KeyboardEventInit) =>
    dispatchKey('keydown', key, target, init);

describe('useSprayCuboidShortcuts', () => {
    it('saves on Enter and clears on Escape', () => {
        const { spray } = setup();

        const enter = pressKey('Enter');
        pressKey('Escape');

        expect(spray.save).toHaveBeenCalledOnce();
        expect(spray.clear).toHaveBeenCalledOnce();
        expect(enter.defaultPrevented).toBe(true);
    });

    it('lets Escape reach other listeners while it clears', () => {
        const { spray, headerKeyDown } = setup();

        const escape = pressKey('Escape');

        expect(spray.clear).toHaveBeenCalledOnce();
        expect(headerKeyDown).toHaveBeenCalledOnce();
        expect(escape.defaultPrevented).toBe(true);
    });

    it('does not reject when the save fails', async () => {
        const { spray } = setup();
        spray.save.mockRejectedValue(new Error('save failed'));
        const onUnhandled = vi.fn();
        process.on('unhandledRejection', onUnhandled);

        pressKey('Enter');
        await new Promise((resolve) => setTimeout(resolve));

        process.off('unhandledRejection', onUnhandled);
        expect(onUnhandled).not.toHaveBeenCalled();
    });

    it('changes the brush size with minus and equals', () => {
        const { spray, headerKeyDown } = setup();

        const minus = pressKey('-');
        pressKey('=');

        expect(spray.stepBrushRadius.mock.calls).toEqual([[-1], [1]]);
        expect(headerKeyDown).not.toHaveBeenCalled();
        expect(minus.defaultPrevented).toBe(true);
    });

    it('does nothing while the tool is inactive', () => {
        const { spray } = setup({ isActive: false });

        pressKey('Enter');
        pressKey('Escape');
        pressKey('-');

        expect(spray.save).not.toHaveBeenCalled();
        expect(spray.clear).not.toHaveBeenCalled();
        expect(spray.stepBrushRadius).not.toHaveBeenCalled();
    });

    it('ignores text inputs, dialogs, modifier keys, and a repeated Enter', () => {
        const { spray } = setup();
        const input = document.createElement('input');
        const dialog = document.createElement('div');
        dialog.setAttribute('role', 'dialog');
        const button = document.createElement('button');
        dialog.append(button);
        document.body.append(input, dialog);

        pressKey('Enter', input);
        pressKey('Enter', button);
        pressKey('Enter', document.body, { ctrlKey: true });
        pressKey('Enter', document.body, { repeat: true });

        expect(spray.save).not.toHaveBeenCalled();
    });

    it('leaves Enter and Escape to focused buttons, menus, lists, and confirmation dialogs', () => {
        const { spray } = setup();
        const button = document.createElement('button');
        const menuItem = document.createElement('div');
        menuItem.setAttribute('role', 'menuitem');
        const option = document.createElement('div');
        option.setAttribute('role', 'option');
        const confirm = document.createElement('button');
        const alertDialog = document.createElement('div');
        alertDialog.setAttribute('role', 'alertdialog');
        alertDialog.append(confirm);
        document.body.append(button, menuItem, option, alertDialog);

        const enter = pressKey('Enter', button);
        pressKey('Escape', button);
        pressKey('Enter', menuItem);
        pressKey('Escape', option);
        pressKey('Enter', confirm);

        expect(spray.save).not.toHaveBeenCalled();
        expect(spray.clear).not.toHaveBeenCalled();
        expect(enter.defaultPrevented).toBe(false);
    });

    it('leaves Enter and Escape to a select and a combobox', () => {
        const { spray } = setup();
        const select = document.createElement('select');
        const combobox = document.createElement('div');
        combobox.setAttribute('role', 'combobox');
        document.body.append(select, combobox);

        const enter = pressKey('Enter', select);
        pressKey('Escape', combobox);

        expect(spray.save).not.toHaveBeenCalled();
        expect(spray.clear).not.toHaveBeenCalled();
        expect(enter.defaultPrevented).toBe(false);
    });

    describe('erasing', () => {
        it('erases while E is held, in both letter cases', () => {
            const { spray } = setup();

            pressKey('e');
            dispatchKey('keyup', 'e');
            pressKey('E', document.body, { shiftKey: true });

            expect(spray.setErasing.mock.calls).toEqual([[true], [false], [true]]);
        });

        it('does not erase on E with Ctrl, Meta, or Alt', () => {
            const { spray } = setup();

            pressKey('e', document.body, { ctrlKey: true });
            pressKey('e', document.body, { metaKey: true });
            pressKey('e', document.body, { altKey: true });

            expect(spray.setErasing).not.toHaveBeenCalled();
        });

        it('stops erasing on an E key up with a modifier or from a text input', () => {
            const { spray } = setup();
            const input = document.createElement('input');
            document.body.append(input);

            pressKey('e');
            dispatchKey('keyup', 'e', document.body, { ctrlKey: true });
            pressKey('e');
            dispatchKey('keyup', 'e', input);

            expect(spray.setErasing.mock.calls).toEqual([[true], [false], [true], [false]]);
        });

        it('stops erasing when the window loses focus', () => {
            const { spray } = setup();

            window.dispatchEvent(new Event('blur'));

            expect(spray.setErasing).toHaveBeenCalledExactlyOnceWith(false);
        });

        it('keeps E from the edit mode shortcut while the tool is active', () => {
            const { headerKeyDown } = setup();

            pressKey('e');

            expect(headerKeyDown).not.toHaveBeenCalled();
        });

        it('leaves E to the edit mode shortcut while the tool is inactive', () => {
            const { spray, headerKeyDown } = setup({ isActive: false });

            pressKey('e');

            expect(headerKeyDown).toHaveBeenCalledOnce();
            expect(spray.setErasing).not.toHaveBeenCalled();
        });

        it('ignores E typed into a text input', () => {
            const { spray, headerKeyDown } = setup();
            const input = document.createElement('input');
            document.body.append(input);
            const inputKeyDown = vi.fn();
            input.addEventListener('keydown', inputKeyDown);

            pressKey('e', input);

            expect(spray.setErasing).not.toHaveBeenCalled();
            expect(inputKeyDown).toHaveBeenCalledOnce();
            expect(headerKeyDown).toHaveBeenCalledOnce();
        });
    });
});
