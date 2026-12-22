import { flushSync } from 'svelte';
import { get } from 'svelte/store';
import { describe, expect, it, vi } from 'vitest';
import { toParamGetter, toParamStore, watchParam } from './hookParam.svelte';

describe('hookParam', () => {
    it('handles a fixed value outside of a component', () => {
        const onValue = vi.fn();

        watchParam('a', onValue);

        expect(onValue.mock.calls).toEqual([['a']]);
        expect(toParamGetter('a')()).toBe('a');
        expect(get(toParamStore('a'))).toBe('a');
    });

    it('follows a getter, and reports each value once', () => {
        const params = $state({ id: 'a', other: 0 });
        const getId = () => (params.other >= 0 ? params.id : '');
        const onValue = vi.fn();
        const values: string[] = [];
        const cleanup = $effect.root(() => {
            watchParam(getId, onValue);
            toParamStore(getId).subscribe((value) => values.push(value));
        });
        expect(onValue.mock.calls).toEqual([['a']]);

        params.other = 1;
        flushSync();
        params.id = 'b';
        flushSync();

        expect(onValue.mock.calls).toEqual([['a'], ['b']]);
        expect(values).toEqual(['a', 'b']);
        expect(toParamGetter(getId)()).toBe('b');
        cleanup();
    });
});
