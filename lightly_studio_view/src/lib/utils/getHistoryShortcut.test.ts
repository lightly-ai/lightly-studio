import { describe, expect, it } from 'vitest';
import { getHistoryShortcut } from './getHistoryShortcut';

describe('getHistoryShortcut', () => {
    it.each([
        { key: 'z', ctrlKey: true, metaKey: false, shiftKey: false, expected: 'undo' },
        { key: 'z', ctrlKey: false, metaKey: true, shiftKey: false, expected: 'undo' },
        { key: 'Z', ctrlKey: true, metaKey: false, shiftKey: true, expected: 'redo' },
        { key: 'Z', ctrlKey: false, metaKey: true, shiftKey: true, expected: 'redo' },
        { key: 'z', ctrlKey: false, metaKey: true, shiftKey: true, expected: 'redo' },
        { key: 'y', ctrlKey: true, metaKey: false, shiftKey: false, expected: 'redo' },
        { key: 'y', ctrlKey: false, metaKey: true, shiftKey: false, expected: null },
        { key: 'z', ctrlKey: false, metaKey: false, shiftKey: false, expected: null },
        { key: 'a', ctrlKey: true, metaKey: false, shiftKey: false, expected: null }
    ])(
        'maps $key with ctrl=$ctrlKey meta=$metaKey shift=$shiftKey to $expected',
        ({ key, ctrlKey, metaKey, shiftKey, expected }) => {
            const event = new KeyboardEvent('keydown', { key, ctrlKey, metaKey, shiftKey });

            expect(getHistoryShortcut(event)).toBe(expected);
        }
    );
});
