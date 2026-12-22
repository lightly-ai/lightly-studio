import { flushSync } from 'svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useDelayedFlag, type UseDelayedFlagReturn } from './useDelayedFlag.svelte';

const setup = () => {
    const source = $state({ flag: false });
    let delayed: UseDelayedFlagReturn | undefined;
    const destroy = $effect.root(() => {
        delayed = useDelayedFlag(() => source.flag, 150);
    });
    const set = (flag: boolean) => {
        source.flag = flag;
        flushSync();
    };
    flushSync();
    return { set, current: () => delayed?.current, destroy };
};

describe('useDelayedFlag', () => {
    beforeEach(() => vi.useFakeTimers());
    afterEach(() => vi.useRealTimers());

    it('becomes true after the flag stays true for the show delay', () => {
        const { set, current, destroy } = setup();
        set(true);
        vi.advanceTimersByTime(149);
        expect(current()).toBe(false);
        vi.advanceTimersByTime(1);
        expect(current()).toBe(true);

        set(false);
        expect(current()).toBe(false);
        destroy();
    });

    it('stays false when the flag clears before the show delay ends', () => {
        const { set, current, destroy } = setup();
        set(true);
        vi.advanceTimersByTime(100);
        set(false);
        vi.advanceTimersByTime(100);
        expect(current()).toBe(false);
        destroy();
    });
});
