import { vi } from 'vitest';
import { onNavigate } from '$app/navigation';
import { useEditLock, useGlobalStorage } from '#lib/hooks/index.ts';
import { TEST_EDIT_LOCK_HOLDER } from '#lib/hooks/useEditLock/editLockHolder.testHelpers.ts';

type NavigateCallback = Parameters<typeof onNavigate>[0];
type Navigation = Parameters<NavigateCallback>[0];

/**
 * Renders a sample screen in edit mode, locks its sample and goes to the grid. The test must mock
 * `onNavigate`.
 */
export function leaveLockedSample(renderScreen: () => void): void {
    const { setEditLock } = useEditLock();
    const { setIsEditingMode } = useGlobalStorage();
    setEditLock('open', TEST_EDIT_LOCK_HOLDER);
    setIsEditingMode(true);
    vi.mocked(onNavigate).mockClear();
    renderScreen();
    setEditLock('locked', TEST_EDIT_LOCK_HOLDER);

    const navigation = {
        from: { route: { id: '/sample' } },
        to: { route: { id: '/grid' } }
    } as unknown as Navigation;
    vi.mocked(onNavigate).mock.calls.forEach(([callback]) => callback(navigation));

    setEditLock('open', TEST_EDIT_LOCK_HOLDER);
}
