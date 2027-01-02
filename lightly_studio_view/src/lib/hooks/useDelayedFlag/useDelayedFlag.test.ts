import { writable } from 'svelte/store';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useDelayedFlag } from './useDelayedFlag';

const SHOW_DELAY_MS = 150;

const setup = () => {
    const flag = writable(false);
    let current = false;
    const unsubscribe = useDelayedFlag(flag, SHOW_DELAY_MS).subscribe((value) => {
        current = value;
    });
    return { flag, current: () => current, unsubscribe };
};

describe('useDelayedFlag', () => {
    beforeEach(() => vi.useFakeTimers());
    afterEach(() => vi.useRealTimers());

    it('becomes true after the flag stays true for the show delay', () => {
        const { flag, current, unsubscribe } = setup();
        flag.set(true);
        vi.advanceTimersByTime(SHOW_DELAY_MS - 1);
        expect(current()).toBe(false);
        vi.advanceTimersByTime(1);
        expect(current()).toBe(true);

        flag.set(false);
        expect(current()).toBe(false);
        unsubscribe();
    });

    it('stays false when the flag clears before the show delay ends', () => {
        const { flag, current, unsubscribe } = setup();
        flag.set(true);
        vi.advanceTimersByTime(SHOW_DELAY_MS / 2);
        flag.set(false);
        vi.advanceTimersByTime(SHOW_DELAY_MS);
        expect(current()).toBe(false);
        unsubscribe();
    });
});
