import { get } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { onNavigate } from '$app/navigation';
import { useEditLock, useGlobalStorage } from '#lib/hooks/index.ts';
import { TEST_EDIT_LOCK_HOLDER } from '#lib/hooks/useEditLock/editLockHolder.testHelpers.ts';
import { useEndEditModeWhenLeavingUneditableSample } from './useEndEditModeWhenLeavingUneditableSample';

type NavigateCallback = Parameters<typeof onNavigate>[0];
type Navigation = Parameters<NavigateCallback>[0];

vi.mock('$app/navigation', () => ({ onNavigate: vi.fn() }));

const SAMPLE_ROUTE = '/images/[sampleId]';
const GRID_ROUTE = '/images';
const { setEditLock } = useEditLock();
const { isEditingMode, setIsEditingMode } = useGlobalStorage();

const navigateFromSampleTo = (routeId: string) => {
    const navigation = {
        from: { route: { id: SAMPLE_ROUTE } },
        to: { route: { id: routeId } }
    } as unknown as Navigation;
    vi.mocked(onNavigate).mock.calls.forEach(([callback]) => callback(navigation));
};

describe('useEndEditModeWhenLeavingUneditableSample', () => {
    beforeEach(() => {
        vi.mocked(onNavigate).mockClear();
        setEditLock('open', TEST_EDIT_LOCK_HOLDER);
        setIsEditingMode(true);
        useEndEditModeWhenLeavingUneditableSample();
    });

    it.each(['pending', 'locked'] as const)(
        'ends edit mode when a %s sample is left for another screen',
        (lock) => {
            setEditLock(lock, TEST_EDIT_LOCK_HOLDER);

            navigateFromSampleTo(GRID_ROUTE);

            setEditLock('open', TEST_EDIT_LOCK_HOLDER);
            expect(get(isEditingMode)).toBe(false);
        }
    );

    it('ends edit mode when the sample after a locked one is left while pending', () => {
        setEditLock('locked', TEST_EDIT_LOCK_HOLDER);
        navigateFromSampleTo(SAMPLE_ROUTE);
        setEditLock('pending', TEST_EDIT_LOCK_HOLDER);

        navigateFromSampleTo(GRID_ROUTE);

        setEditLock('open', TEST_EDIT_LOCK_HOLDER);
        expect(get(isEditingMode)).toBe(false);
    });

    it.each(['pending', 'locked'] as const)(
        'keeps edit mode from a %s sample to the next sample',
        (lock) => {
            setEditLock(lock, TEST_EDIT_LOCK_HOLDER);

            navigateFromSampleTo(SAMPLE_ROUTE);

            setEditLock('open', TEST_EDIT_LOCK_HOLDER);
            expect(get(isEditingMode)).toBe(true);
        }
    );

    it('keeps edit mode when an editable sample is left for another screen', () => {
        navigateFromSampleTo(GRID_ROUTE);

        expect(get(isEditingMode)).toBe(true);
    });
});
