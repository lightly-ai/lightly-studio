import { describe, expect, it } from 'vitest';
import { isIgnoreShortcutsTarget, isOverlayTarget } from './isOverlayTarget';

describe('isOverlayTarget', () => {
    it.each([
        'role="dialog"',
        'role="menu"',
        'role="listbox"',
        'data-popover-content',
        'data-ignore-shortcuts'
    ])('recognizes an overlay and its descendants: %s', (attribute) => {
        const wrapper = document.createElement('div');
        wrapper.innerHTML = `<div ${attribute}><button></button></div>`;
        expect(isOverlayTarget(wrapper.firstElementChild)).toBe(true);
        expect(isOverlayTarget(wrapper.querySelector('button'))).toBe(true);
        expect(isOverlayTarget(wrapper)).toBe(false);
    });
    it('ignores non-element targets', () => {
        expect(isOverlayTarget(null)).toBe(false);
        expect(isOverlayTarget(window)).toBe(false);
    });
});

describe('isIgnoreShortcutsTarget', () => {
    it('recognizes only a region that ignores shortcuts', () => {
        const wrapper = document.createElement('div');
        wrapper.innerHTML =
            '<div data-ignore-shortcuts><button></button></div><div role="dialog"><button></button></div>';
        const [inRegion, inDialog] = wrapper.querySelectorAll('button');
        expect(isIgnoreShortcutsTarget(inRegion)).toBe(true);
        expect(isIgnoreShortcutsTarget(inDialog)).toBe(false);
        expect(isIgnoreShortcutsTarget(null)).toBe(false);
    });
});
