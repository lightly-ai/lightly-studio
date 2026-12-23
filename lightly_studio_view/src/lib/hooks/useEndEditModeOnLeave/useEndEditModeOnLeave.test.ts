import { get } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { TEST_EDIT_LOCK_HOLDER } from '#lib/hooks/useEditLock/editLockHolder.testHelpers.ts';
import { useEditLock } from '#lib/hooks/useEditLock/useEditLock.ts';
import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
import { useEndEditModeOnLeave } from './useEndEditModeOnLeave';

type NavigateCallback = (navigation: unknown) => void;

const { navigateCallbacks } = vi.hoisted(() => ({ navigateCallbacks: [] as NavigateCallback[] }));

vi.mock('$app/navigation', () => ({
    onNavigate: (callback: NavigateCallback) => navigateCallbacks.push(callback)
}));

const SAMPLE_ROUTE = '/images/[sampleId]';
const GRID_ROUTE = '/images';
const { setEditLock } = useEditLock();
const { isEditingMode, setIsEditingMode } = useGlobalStorage();

const navigateFromSampleTo = (routeId: string) =>
    navigateCallbacks[0]({ from: { route: { id: SAMPLE_ROUTE } }, to: { route: { id: routeId } } });

describe('useEndEditModeOnLeave', () => {
    beforeEach(() => {
        navigateCallbacks.length = 0;
        setEditLock('open', TEST_EDIT_LOCK_HOLDER);
        setIsEditingMode(true);
        useEndEditModeOnLeave();
    });

    it('ends edit mode when a locked sample is left for another screen', () => {
        setEditLock('locked', TEST_EDIT_LOCK_HOLDER);

        navigateFromSampleTo(GRID_ROUTE);

        setEditLock('open', TEST_EDIT_LOCK_HOLDER);
        expect(get(isEditingMode)).toBe(false);
    });

    it('keeps edit mode from a locked sample to the next sample', () => {
        setEditLock('locked', TEST_EDIT_LOCK_HOLDER);

        navigateFromSampleTo(SAMPLE_ROUTE);

        setEditLock('open', TEST_EDIT_LOCK_HOLDER);
        expect(get(isEditingMode)).toBe(true);
    });

    it('keeps edit mode when an editable sample is left for another screen', () => {
        navigateFromSampleTo(GRID_ROUTE);

        expect(get(isEditingMode)).toBe(true);
    });
});
