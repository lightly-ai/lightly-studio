import { tick } from 'svelte';

interface UseHeldActiveFieldsReturn {
    /** Whether the field counts as active for the order of the rows. */
    isActive: (id: string, active: boolean) => boolean;
    /** Whether the order changes now because the pointer left the rows. */
    readonly isReleasingByPointer: boolean;
    onpointerenter: () => void;
    onpointerleave: (event: PointerEvent) => void;
    onkeydown: () => void;
    onfocusout: (event: FocusEvent) => void;
}

/**
 * Holds the order of the rows while the user works in them, so a row does not move under the
 * pointer. The order updates when the pointer leaves the rows, or after keyboard input, when
 * the focus leaves them. Safari does not focus a clicked button, so the pointer decides.
 */
export function useHeldActiveFields(getActiveIds: () => string[]): UseHeldActiveFieldsReturn {
    let held = $state<Set<string>>();
    let pointerInside = false;
    let keyboardInside = false;
    let releasingByPointer = false;

    const hold = () => {
        held ??= new Set(getActiveIds());
    };
    const release = () => {
        if (!pointerInside && !keyboardInside) held = undefined;
    };

    return {
        isActive: (id, active) => (held ? held.has(id) : active),
        get isReleasingByPointer() {
            return releasingByPointer;
        },
        onpointerenter: () => {
            pointerInside = true;
            hold();
        },
        onpointerleave: (event) => {
            const rows = event.currentTarget as HTMLElement;
            pointerInside = false;
            // Firefox and Safari fire no `focusout` when the focused control is removed.
            keyboardInside &&= rows.contains(document.activeElement);
            releasingByPointer = true;
            release();
            // `tick` resolves after the rows have moved.
            void tick().then(() => {
                releasingByPointer = false;
            });
        },
        onkeydown: () => {
            keyboardInside = true;
            hold();
        },
        onfocusout: (event) => {
            const rows = event.currentTarget as HTMLElement;
            if (rows.contains(event.relatedTarget as Node | null)) return;
            keyboardInside = false;
            release();
        }
    };
}
