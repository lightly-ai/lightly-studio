import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { writable } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import BreadcrumbHeaderActions from './BreadcrumbHeaderActions.svelte';

const isEditingMode = writable(false);

vi.mock('#lib/hooks/useGlobalStorage.ts', () => ({
    useGlobalStorage: () => ({
        isEditingMode,
        setIsEditingMode: vi.fn(),
        reversibleActions: writable([]),
        redoableActions: writable([]),
        undo: vi.fn(),
        redo: vi.fn()
    })
}));
vi.mock('#lib/hooks/usePostHog.ts', () => ({
    usePostHog: () => ({ trackEvent: vi.fn() })
}));
vi.mock('#lib/hooks/index.ts', async () => ({
    useEditLock: (await import('#lib/hooks/useEditLock/useEditLock.ts')).useEditLock,
    useAuth: () => ({ user: { role: 'editor' } }),
    hasMinimumRole: () => true,
    useOperatorsDialog: () => ({ openOperatorsDialog: vi.fn() }),
    useSettings: () => ({ settingsStore: writable({ key_toggle_edit_mode: 'e' }) })
}));
vi.mock('#lib/hooks/useSettingsDialog/useSettingsDialog.ts', () => ({
    useSettingsDialog: () => ({ openSettingsDialog: vi.fn() })
}));
vi.mock('#lib/hooks/useAuth/useAuth.ts', () => ({
    default: () => ({ user: { role: 'editor' } })
}));

describe('BreadcrumbHeaderActions keyboard focus', () => {
    beforeEach(() => {
        isEditingMode.set(false);
    });

    it('stops on each action button once when tabbing', async () => {
        const user = userEvent.setup();
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        await user.tab();
        expect(screen.getByRole('button', { name: 'Edit annotations' })).toHaveFocus();
        await user.tab();
        expect(screen.getByRole('button', { name: 'Plugins' })).toHaveFocus();
        await user.tab();
        expect(screen.getByRole('button', { name: 'Settings' })).toHaveFocus();
    });

    it('reaches the disabled undo and redo actions and shows each reason once', async () => {
        isEditingMode.set(true);
        const user = userEvent.setup();
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        await user.tab();
        expect(document.activeElement).toHaveAccessibleName('Undo');
        expect(screen.getAllByRole('tooltip').map((tooltip) => tooltip.textContent)).toEqual([
            'No action to undo'
        ]);
        await user.tab();
        expect(document.activeElement).toHaveAccessibleName('Redo');
        expect(screen.getAllByRole('tooltip').map((tooltip) => tooltip.textContent)).toEqual([
            'No action to redo'
        ]);
        await user.tab();
        expect(screen.getByRole('button', { name: 'Finish Editing' })).toHaveFocus();
    });
});
