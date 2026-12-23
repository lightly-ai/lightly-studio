import { get } from 'svelte/store';
import { beforeEach, describe, expect, it } from 'vitest';
import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
import { useEditLock } from './useEditLock';
import { TEST_EDIT_LOCK_HOLDER } from '#lib/hooks/useEditLock/editLockHolder.testHelpers.ts';

const { setEditLock, isEditLocked } = useEditLock();
const { isEditingMode, setIsEditingMode } = useGlobalStorage();

describe('useEditLock', () => {
    beforeEach(() => {
        setEditLock('open', TEST_EDIT_LOCK_HOLDER);
        setIsEditingMode(false);
    });

    it('suspends edit mode while pending and resumes it when the lock opens', () => {
        setIsEditingMode(true);

        setEditLock('pending', TEST_EDIT_LOCK_HOLDER);
        expect(get(isEditLocked)).toBe(true);
        expect(get(isEditingMode)).toBe(false);

        setEditLock('open', TEST_EDIT_LOCK_HOLDER);
        expect(get(isEditLocked)).toBe(false);
        expect(get(isEditingMode)).toBe(true);
    });

    it('ends edit mode when locked', () => {
        setIsEditingMode(true);

        setEditLock('locked', TEST_EDIT_LOCK_HOLDER);
        expect(get(isEditingMode)).toBe(false);

        setEditLock('open', TEST_EDIT_LOCK_HOLDER);
        expect(get(isEditingMode)).toBe(false);
    });

    it.each(['pending', 'locked'] as const)('does not start edit mode while %s', (lock) => {
        setEditLock(lock, TEST_EDIT_LOCK_HOLDER);

        setIsEditingMode(true);

        setEditLock('open', TEST_EDIT_LOCK_HOLDER);
        expect(get(isEditingMode)).toBe(false);
    });
});
