import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import Camera from '@lucide/svelte/icons/camera';
import Grid2x2 from '@lucide/svelte/icons/grid-2x2';
import type { SlotRegistry } from '#lib/extensions/index.ts';
import { registry } from '#lib/extensions/registry.ts';
import FakeSlotItem from '#lib/extensions/ExtensionSlot/FakeSlotItem.test.svelte';
import FakeHeaderActionsItem from '#lib/extensions/ExtensionSlot/FakeHeaderActionsItem.test.svelte';
import FakeSlotWrapper, {
    resetFakeSlotWrapper,
    setFakeSlotWrapper
} from '#lib/extensions/ExtensionSlot/FakeSlotWrapper.test.svelte';
import FakeToggleSlotItem from '#lib/extensions/ExtensionSlot/FakeToggleSlotItem.test.svelte';
import { useEditLock } from '#lib/hooks/useEditLock/useEditLock.ts';
import { TEST_EDIT_LOCK_HOLDER } from '#lib/hooks/useEditLock/editLockHolder.testHelpers.ts';
import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
import WorkspaceHeader from './WorkspaceHeader.svelte';

vi.mock('#lib/extensions/registry.ts', () => ({ registry: {} as SlotRegistry }));

const mocks = vi.hoisted(() => ({
    page: {
        params: { collection_id: 'sequence-collection' },
        data: { collection: { sample_type: 'sequence' } }
    },
    userRole: 'labeler',
    openExportDialog: vi.fn()
}));
vi.mock('$app/state', () => ({ page: mocks.page }));
vi.mock('#lib/hooks/useAuth/useAuth.ts', () => ({
    default: () => ({ user: { role: mocks.userRole } })
}));
vi.mock('#lib/hooks/useExportDialog/useExportDialog.ts', () => ({
    useExportDialog: () => ({ openExportDialog: mocks.openExportDialog })
}));

const toggles = [
    { id: 'orthographic', label: 'Orthographic views', icon: Grid2x2, isActive: false },
    { id: 'camera', label: 'Camera strip', icon: Camera, isActive: true }
];

describe('WorkspaceHeader layout toggles', () => {
    it('shows one pressed-state button per panel', () => {
        render(WorkspaceHeader, {
            sequenceId: 'seq',
            isFullscreen: false,
            onToggleFullscreen: vi.fn(),
            layoutToggles: toggles,
            onToggleLayout: vi.fn()
        });

        expect(screen.getByRole('button', { name: 'Orthographic views' })).toHaveAttribute(
            'aria-pressed',
            'false'
        );
        expect(screen.getByRole('button', { name: 'Camera strip' })).toHaveAttribute(
            'aria-pressed',
            'true'
        );
    });

    it('reports the id of the clicked toggle', async () => {
        const onToggleLayout = vi.fn();
        render(WorkspaceHeader, {
            sequenceId: 'seq',
            isFullscreen: false,
            onToggleFullscreen: vi.fn(),
            layoutToggles: toggles,
            onToggleLayout
        });

        await userEvent.click(screen.getByRole('button', { name: 'Camera strip' }));

        expect(onToggleLayout).toHaveBeenCalledWith('camera');
    });

    it('renders no toggle group without toggles', () => {
        render(WorkspaceHeader, {
            sequenceId: 'seq',
            isFullscreen: false,
            onToggleFullscreen: vi.fn()
        });

        expect(screen.queryByRole('group', { name: 'Workspace layout' })).toBeNull();
    });
});

describe('WorkspaceHeader slots', () => {
    beforeEach(() => {
        delete registry['sample.details.breadcrumb'];
        delete registry['sample.details.notice'];
        resetFakeSlotWrapper();
    });

    it('lets a registered breadcrumb component replace the breadcrumb', () => {
        registry['sample.details.breadcrumb'] = FakeSlotWrapper;
        setFakeSlotWrapper({ rendersFallback: false });
        render(WorkspaceHeader, {
            sequenceId: 'seq',
            sourcePath: [{ label: 'Home', href: '/' }],
            isFullscreen: false,
            onToggleFullscreen: vi.fn()
        });

        expect(screen.getByTestId('fake-slot-wrapper')).toHaveTextContent('seq');
        expect(screen.queryByTestId('workspace-breadcrumb')).not.toBeInTheDocument();
    });

    it('renders the components registered in the notice slot below the header', () => {
        registry['sample.details.notice'] = [FakeSlotItem];
        render(WorkspaceHeader, {
            sequenceId: 'seq',
            isFullscreen: false,
            onToggleFullscreen: vi.fn()
        });

        const notice = screen.getByTestId('fake-slot-item');
        expect(notice).toHaveTextContent('seq');
        expect(screen.getByTestId('workspace-header').compareDocumentPosition(notice)).toBe(
            Node.DOCUMENT_POSITION_FOLLOWING
        );
    });

    it('mounts the notice again for another sequence', async () => {
        registry['sample.details.notice'] = [FakeSlotItem];
        const props = { sequenceId: 'seq', isFullscreen: false, onToggleFullscreen: vi.fn() };
        const { rerender } = render(WorkspaceHeader, props);
        const firstNotice = screen.getByTestId('fake-slot-item');

        await rerender({ ...props, sequenceId: 'seq-2' });

        const secondNotice = screen.getByTestId('fake-slot-item');
        expect(secondNotice).toHaveTextContent('seq-2');
        expect(secondNotice).not.toBe(firstNotice);
    });
});

describe('WorkspaceHeader header actions slot', () => {
    beforeEach(() => {
        delete registry['sample.details.header-actions'];
    });

    it('renders registered components with the sequence id and href builder', () => {
        registry['sample.details.header-actions'] = [FakeHeaderActionsItem];
        render(WorkspaceHeader, {
            sequenceId: 'seq',
            isFullscreen: false,
            onToggleFullscreen: vi.fn(),
            toSampleHref: (id: string) => `/mcap-sequences/${id}`
        });

        const item = screen.getByTestId('fake-header-actions-item');
        expect(item).toHaveTextContent('seq');
        expect(item).toHaveAttribute('data-href', '/mcap-sequences/x');
    });

    it('renders nothing without a href builder', () => {
        registry['sample.details.header-actions'] = [FakeHeaderActionsItem];
        render(WorkspaceHeader, {
            sequenceId: 'seq',
            isFullscreen: false,
            onToggleFullscreen: vi.fn()
        });

        expect(screen.queryByTestId('fake-header-actions-item')).not.toBeInTheDocument();
    });
});

describe('WorkspaceHeader toggle slot', () => {
    beforeEach(() => {
        delete registry['sequence.header.toggle'];
    });

    it('renders the toggle slot after the layout toggles', () => {
        registry['sequence.header.toggle'] = [FakeToggleSlotItem];
        render(WorkspaceHeader, {
            sequenceId: 'seq',
            isFullscreen: false,
            onToggleFullscreen: vi.fn(),
            layoutToggles: [toggles[0]]
        });

        const item = screen.getByTestId('fake-toggle-slot-item');
        const layoutToggle = screen.getByRole('button', { name: 'Orthographic views' });
        const fullscreen = screen.getByRole('button', { name: 'Enter fullscreen' });
        expect(item).toHaveTextContent('seq');
        expect(layoutToggle.compareDocumentPosition(item)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
        expect(item.compareDocumentPosition(fullscreen)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    });

    it('renders the toggle slot without OSS layout toggles', () => {
        registry['sequence.header.toggle'] = [FakeToggleSlotItem];
        render(WorkspaceHeader, {
            sequenceId: 'seq',
            isFullscreen: false,
            onToggleFullscreen: vi.fn(),
            layoutToggles: []
        });

        expect(screen.getByTestId('fake-toggle-slot-item')).toBeInTheDocument();
    });
});

describe('WorkspaceHeader actions', () => {
    const defaultProps = {
        sequenceId: 'seq',
        isFullscreen: false,
        onToggleFullscreen: vi.fn(),
        layoutToggles: toggles,
        toSampleHref: (id: string) => `/mcap-sequences/${id}`
    };
    const getButtonNames = () =>
        screen.getAllByRole('button').map((button) => button.getAttribute('aria-label'));

    beforeEach(() => {
        vi.clearAllMocks();
        mocks.userRole = 'labeler';
        mocks.page.data.collection.sample_type = 'sequence';
        useGlobalStorage().setIsEditingMode(false);
        useEditLock().setEditLock('open', TEST_EDIT_LOCK_HOLDER);
        delete registry['sample.details.header-actions'];
    });

    it('shows the batch actions, the edit and screen actions, the toggles and fullscreen in order', () => {
        mocks.userRole = 'editor';
        registry['sample.details.header-actions'] = [FakeHeaderActionsItem];
        render(WorkspaceHeader, defaultProps);

        expect(getButtonNames()).toEqual([
            'Edit annotations',
            'Plugins',
            'Export',
            'Settings',
            'Orthographic views',
            'Camera strip',
            'Enter fullscreen'
        ]);
        expect(
            screen
                .getByTestId('fake-header-actions-item')
                .compareDocumentPosition(screen.getByRole('button', { name: 'Edit annotations' }))
        ).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    });

    it('shows Undo, Redo and Finish Editing instead of Edit while editing', () => {
        useGlobalStorage().setIsEditingMode(true);
        render(WorkspaceHeader, defaultProps);

        expect(getButtonNames().slice(0, 4)).toEqual(['Undo', 'Redo', 'Finish Editing', 'Export']);
    });

    it.each([
        { role: 'viewer', actions: ['Export'] },
        { role: 'labeler', actions: ['Edit annotations', 'Export'] },
        { role: 'editor', actions: ['Edit annotations', 'Plugins', 'Export', 'Settings'] }
    ])('shows the actions that a $role may use', ({ role, actions }) => {
        mocks.userRole = role;
        render(WorkspaceHeader, { ...defaultProps, layoutToggles: [] });

        expect(getButtonNames()).toEqual([...actions, 'Enter fullscreen']);
    });

    it('opens the export of the collection in the URL', async () => {
        render(WorkspaceHeader, defaultProps);

        await userEvent.click(screen.getByRole('button', { name: 'Export' }));

        expect(mocks.openExportDialog).toHaveBeenCalledExactlyOnceWith({
            collectionId: 'sequence-collection'
        });
    });

    it('hides Export in a group collection, which has no export', () => {
        mocks.page.data.collection.sample_type = 'group';
        render(WorkspaceHeader, defaultProps);

        expect(screen.queryByRole('button', { name: 'Export' })).not.toBeInTheDocument();
    });

    it('disables Edit while the edit lock is not open', () => {
        useEditLock().setEditLock('locked', TEST_EDIT_LOCK_HOLDER);
        render(WorkspaceHeader, defaultProps);

        expect(screen.getByRole('button', { name: 'Edit annotations' })).toBeDisabled();
    });

    it('shows only the toggles and the exit button in fullscreen', () => {
        mocks.userRole = 'editor';
        render(WorkspaceHeader, { ...defaultProps, isFullscreen: true });

        expect(getButtonNames()).toEqual(['Orthographic views', 'Camera strip', 'Exit fullscreen']);
    });
});
