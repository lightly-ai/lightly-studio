import { get } from 'svelte/store';
import { vi } from 'vitest';
import { onNavigate } from '$app/navigation';
import { TEST_EDIT_LOCK_HOLDER } from '#lib/hooks/useEditLock/editLockHolder.testHelpers.ts';
import { useEditLock } from '#lib/hooks/useEditLock/useEditLock.ts';
import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';

/**
 * Renders a sample screen in edit mode, locks its sample and goes to the grid. Returns whether
 * edit mode is on there. The test must mock `onNavigate`.
 */
export function isEditingAfterLeavingLockedSample(renderScreen: () => void): boolean {
    const { setEditLock } = useEditLock();
    const { isEditingMode, setIsEditingMode } = useGlobalStorage();
    setEditLock('open', TEST_EDIT_LOCK_HOLDER);
    setIsEditingMode(true);
    vi.mocked(onNavigate).mockClear();
    renderScreen();
    setEditLock('locked', TEST_EDIT_LOCK_HOLDER);

    const navigation = { from: { route: { id: '/sample' } }, to: { route: { id: '/grid' } } };
    vi.mocked(onNavigate).mock.calls.forEach(([callback]) =>
        callback(navigation as unknown as Parameters<typeof callback>[0])
    );

    setEditLock('open', TEST_EDIT_LOCK_HOLDER);
    return get(isEditingMode);
}
