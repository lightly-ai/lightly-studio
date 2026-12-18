import { render } from '@testing-library/svelte';
import { get } from 'svelte/store';
import { describe, expect, it } from 'vitest';
import { useEditLock } from '#lib/hooks/useEditLock/useEditLock.ts';
import HoldEditLockHarness from './HoldEditLockHarness.test.svelte';

describe('holdEditLock', () => {
    it('follows the lock and opens it on unmount', async () => {
        const { editLock } = useEditLock();
        const { rerender, unmount } = render(HoldEditLockHarness, { lock: 'pending' });
        expect(get(editLock)).toBe('pending');

        await rerender({ lock: 'locked' });
        expect(get(editLock)).toBe('locked');

        unmount();
        expect(get(editLock)).toBe('open');
    });

    it('keeps the lock of a holder when another holder unmounts', () => {
        const { editLock } = useEditLock();
        render(HoldEditLockHarness, { lock: 'locked' });
        const other = render(HoldEditLockHarness, { lock: 'pending' });
        expect(get(editLock)).toBe('locked');

        other.unmount();
        expect(get(editLock)).toBe('locked');
    });

    it('does not open between two locks', async () => {
        const { editLock } = useEditLock();
        const { rerender } = render(HoldEditLockHarness, { lock: 'pending' });
        const seen: string[] = [];
        const unsubscribe = editLock.subscribe((lock) => seen.push(lock));

        await rerender({ lock: 'locked' });

        unsubscribe();
        expect(seen).toEqual(['pending', 'locked']);
    });
});
