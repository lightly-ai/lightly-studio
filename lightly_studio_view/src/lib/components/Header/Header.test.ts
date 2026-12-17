import { describe, it, expect, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import { readable, writable } from 'svelte/store';
import Header from './Header.svelte';
import * as appState from '$app/state';
import '@testing-library/jest-dom';
import { Page } from '@sveltejs/kit';
import type { ReversibleAction } from '$lib/hooks/useGlobalStorage';
import type { CollectionView } from '$lib/api/lightly_studio_local';
import { useHasEmbeddings } from '$lib/hooks/useHasEmbeddings/useHasEmbeddings';

import { useCollectionWithChildren } from '$lib/hooks/useCollection/useCollection';
import useAuth from '$lib/hooks/useAuth/useAuth';
import { toast } from 'svelte-sonner';

vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn() } }));

const { globalStorage } = vi.hoisted(() => ({
    globalStorage: { current: {} as Record<string, unknown> }
}));

vi.mock('$lib/hooks/useGlobalStorage', () => ({
    useGlobalStorage: () => globalStorage.current
}));

vi.mock('$lib/api/lightly_studio_local', async (importOriginal) => {
    const actual = await importOriginal();
    return {
        ...actual,
        readRootCollection: vi.fn()
    };
});

vi.mock('$lib/hooks/useCollection/useCollection', () => {
    return {
        useCollection: vi.fn(),
        useCollectionWithChildren: vi.fn()
    };
});

vi.mock('$lib/hooks/useHasEmbeddings/useHasEmbeddings', () => ({
    useHasEmbeddings: vi.fn()
}));

vi.mock('$lib/hooks/useAuth/useAuth', async (importOriginal) => {
    const actual = await importOriginal();
    return {
        ...actual,
        default: vi.fn()
    };
});

describe('Header', () => {
    const mockCollection: CollectionView = {
        collection_id: 'test-collection',
        name: 'Test Collection',
        sample_type: 'image',
        created_at: new Date('2023-01-01'),
        updated_at: new Date('2023-01-02')
    };

    interface SetupProps {
        isEditingMode: boolean;
        reversibleActions?: ReversibleAction[];
        redoableActions?: ReversibleAction[];
        undo?: vi.Mock;
        redo?: vi.Mock;
        collection?: CollectionView;
        user?: { username: string; email: string; role: string } | null;
    }

    const mockPage = (props: SetupProps) => {
        const setIsEditingModeSpy = vi.fn();
        const undoSpy = props.undo || vi.fn();
        const redoSpy = props.redo || vi.fn();
        globalStorage.current = {
            isEditingMode: writable(props?.isEditingMode),
            setIsEditingMode: setIsEditingModeSpy,
            reversibleActions: writable(props.reversibleActions || []),
            redoableActions: writable(props.redoableActions || []),
            undo: undoSpy,
            redo: redoSpy,
            setCollection: vi.fn()
        };
        vi.spyOn(appState, 'page', 'get').mockReturnValue({
            data: {},
            params: {
                collection_id: props.collection?.collection_id || 'test-collection'
            },
            route: {
                id: null,
                uid: null,
                pattern: '/datasets/[dataset_id]/[collection_type]/[collection_id]/images'
            }
        } as unknown as Page<Record<string, string>, string | null>);
        return { setIsEditingModeSpy, undoSpy, redoSpy };
    };

    const setup = (props: SetupProps = { isEditingMode: false }) => {
        const { setIsEditingModeSpy, undoSpy, redoSpy } = mockPage(props);

        (useCollectionWithChildren as unknown as vi.Mock).mockReturnValue({
            collection: readable({
                isSuccess: true,
                data: {
                    sample_type: 'image',
                    collection_id: props.collection?.collection_id || 'test-collection',
                    name: 'Root Collection',
                    children: []
                }
            })
        });

        useHasEmbeddings.mockReturnValue(
            readable({
                data: true,
                isLoading: false,
                error: null
            })
        );

        (useAuth as unknown as vi.Mock).mockReturnValue({
            user: props.user ?? null,
            token: props.user ? 'mock-token' : undefined,
            isAuthenticated: !!props.user
        });

        return {
            setIsEditingModeSpy,
            undoSpy,
            redoSpy,
            collection: props.collection || mockCollection
        };
    };

    beforeEach(setup);

    describe('Edit Mode button', () => {
        it('renders Edit Annotations button when not in editing mode', () => {
            const { collection } = setup();

            render(Header, { props: { collection } });

            const editButton = screen.getByTestId('header-editing-mode-button');

            expect(editButton).toBeInTheDocument();
            expect(editButton).toHaveTextContent('Edit annotations');
        });

        it('renders Finish Editing button when in editing mode', () => {
            const { collection } = setup({
                isEditingMode: true
            });

            render(Header, { props: { collection } });

            const doneButton = screen.getByTestId('header-editing-mode-button');
            expect(doneButton).toBeInTheDocument();
            expect(doneButton).toHaveTextContent('Finish Editing');
        });

        it('calls setIsEditingMode with true when isEditingMode is false', () => {
            const { setIsEditingModeSpy, collection } = setup();

            render(Header, { props: { collection } });
            const editButton = screen.getByTestId('header-editing-mode-button');

            fireEvent.click(editButton);

            expect(setIsEditingModeSpy).toHaveBeenCalledWith(true);
        });

        it('calls setIsEditingMode with false when isEditingMode is true', () => {
            const { setIsEditingModeSpy, collection } = setup({
                isEditingMode: true
            });

            render(Header, { props: { collection } });
            const doneButton = screen.getByTestId('header-editing-mode-button');

            fireEvent.click(doneButton);

            expect(setIsEditingModeSpy).toHaveBeenCalledWith(false);
        });
    });

    describe('Undo button', () => {
        it('should not render undo button when not in editing mode', () => {
            const { collection } = setup({ isEditingMode: false });

            render(Header, { props: { collection } });

            const undoButton = screen.queryByTestId('header-reverse-action-button');
            expect(undoButton).not.toBeInTheDocument();
        });

        it('should render disabled undo button when in editing mode with no reversible actions', () => {
            const { collection } = setup({
                isEditingMode: true,
                reversibleActions: []
            });

            render(Header, { props: { collection } });

            const undoButton = screen.getByTestId('header-reverse-action-button');
            expect(undoButton).toBeInTheDocument();
            expect(undoButton).toBeDisabled();
            expect(undoButton).toHaveAttribute('title', 'No action to undo');
        });

        it('should render enabled undo button when in editing mode with reversible actions', () => {
            const mockAction = {
                id: 'test-action',
                description: 'Test reversible action',
                execute: vi.fn(),
                timestamp: new Date()
            };

            const { collection } = setup({
                isEditingMode: true,
                reversibleActions: [mockAction]
            });

            render(Header, { props: { collection } });

            const undoButton = screen.getByTestId('header-reverse-action-button');
            expect(undoButton).toBeInTheDocument();
            expect(undoButton).not.toBeDisabled();
            expect(undoButton).toHaveAttribute('title', 'Undo: Test reversible action');
        });

        it('should call undo when undo button is clicked', async () => {
            const mockAction = {
                id: 'test-action',
                description: 'Test reversible action',
                execute: vi.fn(),
                timestamp: new Date()
            };

            const undoMock = vi.fn().mockResolvedValue(undefined);

            const { collection } = setup({
                isEditingMode: true,
                reversibleActions: [mockAction],
                undo: undoMock
            });

            render(Header, { props: { collection } });

            const undoButton = screen.getByTestId('header-reverse-action-button');
            await fireEvent.click(undoButton);

            expect(undoMock).toHaveBeenCalledOnce();
        });

        it('should show most recent action description in tooltip', () => {
            const mockAction1 = {
                id: 'action-1',
                description: 'First action',
                execute: vi.fn(),
                timestamp: new Date('2023-01-01')
            };

            const mockAction2 = {
                id: 'action-2',
                description: 'Most recent action',
                execute: vi.fn(),
                timestamp: new Date('2023-01-02')
            };

            const { collection } = setup({
                isEditingMode: true,
                reversibleActions: [mockAction2, mockAction1] // Most recent first
            });

            render(Header, { props: { collection } });

            const undoButton = screen.getByTestId('header-reverse-action-button');
            expect(undoButton).toHaveAttribute('title', 'Undo: Most recent action');
        });

        it('should handle async undo calls', async () => {
            const mockAction = {
                id: 'async-action',
                description: 'Async action',
                execute: vi.fn(),
                timestamp: new Date()
            };

            const undoMock = vi.fn().mockImplementation(async () => {
                await new Promise((resolve) => setTimeout(resolve, 10));
            });

            const { collection } = setup({
                isEditingMode: true,
                reversibleActions: [mockAction],
                undo: undoMock
            });

            render(Header, { props: { collection } });

            const undoButton = screen.getByTestId('header-reverse-action-button');

            await fireEvent.click(undoButton);

            expect(undoMock).toHaveBeenCalledOnce();
            await vi.waitFor(() => expect(undoButton).toHaveAttribute('aria-busy', 'false'));
        });

        it('shows a spinning loader and blocks a second undo while the undo runs', async () => {
            let finishUndo!: () => void;
            const undoMock = vi
                .fn()
                .mockReturnValue(new Promise<void>((resolve) => (finishUndo = resolve)));
            const { collection } = setup({
                isEditingMode: true,
                reversibleActions: [
                    {
                        id: 'slow-action',
                        description: 'Slow action',
                        execute: vi.fn(),
                        timestamp: new Date()
                    }
                ],
                undo: undoMock
            });
            render(Header, { props: { collection } });
            const undoButton = screen.getByTestId('header-reverse-action-button');

            await fireEvent.click(undoButton);
            await fireEvent.click(undoButton);

            expect(undoButton).toBeDisabled();
            expect(undoButton).toHaveAttribute('aria-busy', 'true');
            expect(undoButton.querySelector('.animate-spin')).not.toBeNull();
            expect(undoMock).toHaveBeenCalledOnce();

            finishUndo();
            await vi.waitFor(() => expect(undoButton).not.toBeDisabled());
            expect(undoButton.querySelector('.animate-spin')).toBeNull();
        });

        it('reports a failed undo and enables the button again', async () => {
            const undoMock = vi.fn().mockRejectedValue(new Error('failed'));
            const { collection } = setup({
                isEditingMode: true,
                reversibleActions: [
                    { id: 'action', description: 'Action', execute: vi.fn(), timestamp: new Date() }
                ],
                undo: undoMock
            });
            render(Header, { props: { collection } });
            const undoButton = screen.getByTestId('header-reverse-action-button');

            await fireEvent.click(undoButton);

            await vi.waitFor(() => expect(undoButton).not.toBeDisabled());
            expect(toast.error).toHaveBeenCalledWith('Failed to undo. Please try again.');
        });

        it('should not call undo when no actions are available', async () => {
            const undoMock = vi.fn();

            const { collection } = setup({
                isEditingMode: true,
                reversibleActions: [],
                undo: undoMock
            });

            render(Header, { props: { collection } });

            const undoButton = screen.getByTestId('header-reverse-action-button');
            await fireEvent.click(undoButton);

            expect(undoMock).not.toHaveBeenCalled();
        });
    });

    describe('Undo shortcut', () => {
        it('calls undo once for one Ctrl+Z press', async () => {
            const { undoSpy, redoSpy, collection } = setup({
                isEditingMode: true,
                reversibleActions: [
                    { id: 'a', description: 'Action', execute: vi.fn(), timestamp: new Date() }
                ]
            });
            render(Header, { props: { collection } });

            await fireEvent.keyDown(window, { key: 'z', ctrlKey: true });

            expect(undoSpy).toHaveBeenCalledOnce();
            expect(redoSpy).not.toHaveBeenCalled();
        });
    });

    describe('Redo button', () => {
        const redoableAction = {
            id: 'redo-action',
            description: 'Delete annotation',
            execute: vi.fn(),
            redo: vi.fn(),
            timestamp: new Date(),
            groupId: 'group-1'
        };

        it('disables Redo with a hint when nothing was undone', () => {
            const { collection } = setup({ isEditingMode: true });

            render(Header, { props: { collection } });

            const redoButton = screen.getByTestId('header-redo-button');
            expect(redoButton).toBeDisabled();
            expect(redoButton).toHaveAttribute('title', 'No action to redo');
        });

        it('enables Redo and titles it with the latest undone action', () => {
            const { collection } = setup({
                isEditingMode: true,
                redoableActions: [redoableAction]
            });

            render(Header, { props: { collection } });

            const redoButton = screen.getByTestId('header-redo-button');
            expect(redoButton).not.toBeDisabled();
            expect(redoButton).toHaveAttribute('title', 'Redo: Delete annotation');
        });

        it('calls redo when Redo is clicked', async () => {
            const redoMock = vi.fn().mockResolvedValue(undefined);
            const { collection } = setup({
                isEditingMode: true,
                redoableActions: [redoableAction],
                redo: redoMock
            });
            render(Header, { props: { collection } });

            await fireEvent.click(screen.getByTestId('header-redo-button'));

            expect(redoMock).toHaveBeenCalledOnce();
        });

        it('disables Redo while an undo runs', async () => {
            let finishUndo!: () => void;
            const undoMock = vi
                .fn()
                .mockReturnValue(new Promise<void>((resolve) => (finishUndo = resolve)));
            const { collection } = setup({
                isEditingMode: true,
                reversibleActions: [redoableAction],
                redoableActions: [redoableAction],
                undo: undoMock
            });
            render(Header, { props: { collection } });

            await fireEvent.click(screen.getByTestId('header-reverse-action-button'));

            expect(screen.getByTestId('header-redo-button')).toBeDisabled();
            finishUndo();
            await vi.waitFor(() =>
                expect(screen.getByTestId('header-redo-button')).not.toBeDisabled()
            );
        });

        it('redoes on Ctrl+Shift+Z and calls it once per key press', async () => {
            const { redoSpy, undoSpy, collection } = setup({
                isEditingMode: true,
                redoableActions: [redoableAction]
            });
            render(Header, { props: { collection } });

            await fireEvent.keyDown(window, { key: 'Z', ctrlKey: true, shiftKey: true });

            expect(redoSpy).toHaveBeenCalledOnce();
            expect(undoSpy).not.toHaveBeenCalled();
        });

        it('redoes on Ctrl+Y but not on Cmd+Y', async () => {
            const { redoSpy, collection } = setup({
                isEditingMode: true,
                redoableActions: [redoableAction]
            });
            render(Header, { props: { collection } });

            await fireEvent.keyDown(window, { key: 'y', metaKey: true });
            expect(redoSpy).not.toHaveBeenCalled();

            await fireEvent.keyDown(window, { key: 'y', ctrlKey: true });
            expect(redoSpy).toHaveBeenCalledOnce();
        });

        it('ignores the redo shortcuts when edit mode is off', async () => {
            const { redoSpy, collection } = setup({
                isEditingMode: false,
                redoableActions: [redoableAction]
            });
            render(Header, { props: { collection } });

            await fireEvent.keyDown(window, { key: 'Z', ctrlKey: true, shiftKey: true });
            await fireEvent.keyDown(window, { key: 'y', ctrlKey: true });

            expect(redoSpy).not.toHaveBeenCalled();
        });
    });

    describe('Role-based gating of Edit Annotations button', () => {
        it('should show edit button for labeler role', () => {
            const { collection } = setup({
                isEditingMode: false,
                user: { username: 'labeler', email: 'labeler@test.com', role: 'labeler' }
            });

            render(Header, { props: { collection } });

            expect(screen.getByTestId('header-editing-mode-button')).toBeInTheDocument();
        });

        it('should show edit button for editor role', () => {
            const { collection } = setup({
                isEditingMode: false,
                user: { username: 'editor', email: 'editor@test.com', role: 'editor' }
            });

            render(Header, { props: { collection } });

            expect(screen.getByTestId('header-editing-mode-button')).toBeInTheDocument();
        });

        it('should show edit button for admin role', () => {
            const { collection } = setup({
                isEditingMode: false,
                user: { username: 'admin', email: 'admin@test.com', role: 'admin' }
            });

            render(Header, { props: { collection } });

            expect(screen.getByTestId('header-editing-mode-button')).toBeInTheDocument();
        });

        it('should hide edit button for viewer role', () => {
            const { collection } = setup({
                isEditingMode: false,
                user: { username: 'viewer', email: 'viewer@test.com', role: 'viewer' }
            });

            render(Header, { props: { collection } });

            expect(screen.queryByTestId('header-editing-mode-button')).not.toBeInTheDocument();
        });

        it('should show edit button when no user (OSS standalone)', () => {
            const { collection } = setup({
                isEditingMode: false,
                user: null
            });

            render(Header, { props: { collection } });

            expect(screen.getByTestId('header-editing-mode-button')).toBeInTheDocument();
        });
    });

    describe('Role-based gating of keyboard shortcuts', () => {
        it('should not toggle edit mode via keyboard for viewer role', async () => {
            const { setIsEditingModeSpy, collection } = setup({
                isEditingMode: false,
                user: { username: 'viewer', email: 'viewer@test.com', role: 'viewer' }
            });

            render(Header, { props: { collection } });

            await fireEvent.keyDown(window, { key: 'e' });

            expect(setIsEditingModeSpy).not.toHaveBeenCalled();
        });

        it('should toggle edit mode via keyboard for labeler role', async () => {
            const { setIsEditingModeSpy, collection } = setup({
                isEditingMode: false,
                user: { username: 'labeler', email: 'labeler@test.com', role: 'labeler' }
            });

            render(Header, { props: { collection } });

            await fireEvent.keyDown(window, { key: 'e' });

            expect(setIsEditingModeSpy).toHaveBeenCalledWith(true);
        });

        it('should toggle edit mode via keyboard when no user (OSS standalone)', async () => {
            const { setIsEditingModeSpy, collection } = setup({
                isEditingMode: false,
                user: null
            });

            render(Header, { props: { collection } });

            await fireEvent.keyDown(window, { key: 'e' });

            expect(setIsEditingModeSpy).toHaveBeenCalledWith(true);
        });
    });

    describe('User Avatar', () => {
        it('should render user avatar for enterprise version (user logged in)', () => {
            const mockUser = {
                username: 'testuser',
                email: 'test@test.com',
                role: 'admin'
            };

            const { collection } = setup({
                isEditingMode: false,
                user: mockUser
            });

            render(Header, { props: { collection } });

            const userAvatar = screen.getByTestId('header-user-avatar');
            expect(userAvatar).toBeInTheDocument();
        });

        it('should not render user avatar for OSS version (no user logged in)', () => {
            const { collection } = setup({
                isEditingMode: false,
                user: null
            });

            render(Header, { props: { collection } });

            const userAvatar = screen.queryByTestId('header-user-avatar');
            expect(userAvatar).not.toBeInTheDocument();
        });
    });

    describe('Dataset navigation by role', () => {
        // The header shows the dataset logo link and menu once the root collection loads.
        const loadRootCollection = () =>
            (useCollectionWithChildren as unknown as vi.Mock).mockReturnValue({
                collection: {
                    data: {
                        sample_type: 'image',
                        collection_id: 'root-collection',
                        name: 'Root Collection',
                        children: []
                    }
                }
            });

        const renderAs = (role: string | null) => {
            const { collection } = setup({
                isEditingMode: false,
                user: role ? { username: role, email: `${role}@test.com`, role } : null
            });
            loadRootCollection();
            render(Header, { props: { collection } });
        };

        it('sends a labeler from the logo to the workspace projects with a full page load', () => {
            renderAs('labeler');

            const logo = screen.getByTestId('header-logo-link');
            expect(logo).toHaveAttribute('href', '/workspace/projects');
            expect(logo).toHaveAttribute('data-sveltekit-reload');
        });

        it.each(['viewer', 'editor', 'admin', null])(
            'keeps the logo on the dataset home for role %s',
            (role) => {
                renderAs(role);

                const logo = screen.getByTestId('header-logo-link');
                expect(logo).toHaveAttribute(
                    'href',
                    '/datasets/root-collection/image/root-collection'
                );
                expect(logo).not.toHaveAttribute('data-sveltekit-reload');
            }
        );

        it('hides the dataset navigation menu from a labeler', () => {
            renderAs('labeler');

            expect(screen.queryByTestId('navigation-menu')).not.toBeInTheDocument();
        });

        it.each(['viewer', 'editor', 'admin', null])(
            'shows the dataset navigation menu for role %s',
            (role) => {
                renderAs(role);

                expect(screen.getByTestId('navigation-menu')).toBeInTheDocument();
            }
        );
    });
});
