/**
 * Checks if an event target is inside an overlay (dialog, menu, listbox, popover) or inside a
 * region marked with `data-ignore-shortcuts`, where window-level keyboard shortcuts are ignored.
 * The controls in such a region handle their keys themselves.
 */
export const isOverlayTarget = (target: EventTarget | null): boolean =>
    target instanceof Element &&
    target.closest(
        '[role="dialog"], [role="menu"], [role="listbox"], [data-popover-content], [data-ignore-shortcuts]'
    ) !== null;

/**
 * Checks if an event target is inside a region marked with `data-ignore-shortcuts` only. For
 * shortcuts that still apply inside dialogs.
 */
export const isIgnoreShortcutsTarget = (target: EventTarget | null): boolean =>
    target instanceof Element && target.closest('[data-ignore-shortcuts]') !== null;
