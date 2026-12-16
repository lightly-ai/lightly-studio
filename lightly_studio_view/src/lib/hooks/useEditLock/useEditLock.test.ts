import { get } from 'svelte/store';
import { beforeEach, describe, expect, it } from 'vitest';
import { useGlobalStorage } from '$lib/hooks/useGlobalStorage';
import { useEditLock } from './useEditLock';

const { setEditLock, isEditLocked } = useEditLock();
const { isEditingMode, setIsEditingMode } = useGlobalStorage();

describe('useEditLock', () => {
    beforeEach(() => {
        setEditLock('open');
        setIsEditingMode(false);
    });

    it('suspends edit mode while pending and resumes it when the lock opens', () => {
        setIsEditingMode(true);

        setEditLock('pending');
        expect(get(isEditLocked)).toBe(true);
        expect(get(isEditingMode)).toBe(false);

        setEditLock('open');
        expect(get(isEditLocked)).toBe(false);
        expect(get(isEditingMode)).toBe(true);
    });

    it('ends edit mode when locked', () => {
        setIsEditingMode(true);

        setEditLock('locked');
        expect(get(isEditingMode)).toBe(false);

        setEditLock('open');
        expect(get(isEditingMode)).toBe(false);
    });

    it.each(['pending', 'locked'] as const)('does not start edit mode while %s', (lock) => {
        setEditLock(lock);

        setIsEditingMode(true);

        setEditLock('open');
        expect(get(isEditingMode)).toBe(false);
    });
});
