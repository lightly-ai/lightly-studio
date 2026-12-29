import {
    addSampleIdsToTagId,
    addSamplesToTagByFilter,
    createTag,
    createTagWithSamplesByFilter,
    deleteTag,
    renameTag
} from '#lib/api/lightly_studio_local/index.ts';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { get, readable, writable } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import TagsMenu from './TagsMenu.svelte';
import type { TagByFilterBody } from '#lib/api/lightly_studio_local/index.ts';
import type { TagView } from '#lib/services/types.ts';
import { toast } from 'svelte-sonner';
import useAuth from '#lib/hooks/useAuth/useAuth.ts';

type SelectAllSnapshot = { filter: TagByFilterBody['filter']; size: number };

const mocks = vi.hoisted(() => ({
    tags: [] as TagView[],
    tagsSelected: new Set<string>(),
    selectedSampleIdsByCollection: {} as Record<string, Set<string>>,
    selectedSampleAnnotationCropIds: {} as Record<string, Set<string>>,
    selectAllSnapshotByCollection: {} as Record<string, SelectAllSnapshot | null>,
    selectAllAnnotationSnapshotByCollection: {} as Record<string, SelectAllSnapshot | null>,

    trackEvent: vi.fn(),
    loadTags: vi.fn(),
    invalidateGridQueries: vi.fn(),
    tagSelectionToggle: vi.fn(),

    setTagsSelected: vi.fn(),
    clearTagSelected: vi.fn()
}));

vi.mock('#lib/api/lightly_studio_local/index.ts', async () => {
    const actual = await vi.importActual('#lib/api/lightly_studio_local/index.ts');
    return {
        ...actual,
        createTag: vi.fn(),
        createTagWithSamplesByFilter: vi.fn(),
        addSampleIdsToTagId: vi.fn(),
        addSamplesToTagByFilter: vi.fn(),
        deleteTag: vi.fn(),
        renameTag: vi.fn()
    };
});

const activePanel = writable('none');
vi.mock('#lib/hooks/useTags/useTags.js', () => ({
    useTags: vi.fn(() => ({
        tags: readable(mocks.tags),
        tagsSelected: readable(mocks.tagsSelected),
        tagSelectionToggle: mocks.tagSelectionToggle,
        filterToTag: (id: string) => {
            mocks.tagsSelected = new Set([id]);
        },
        setTagsSelected: mocks.setTagsSelected,
        loadTags: mocks.loadTags,
        clearTagSelected: mocks.clearTagSelected
    }))
}));

vi.mock('#lib/hooks/useInvalidateAnnotationGridQueries/index.ts', () => ({
    useInvalidateAnnotationGridQueries: () => mocks.invalidateGridQueries
}));

vi.mock('#lib/hooks/usePostHog.ts', () => ({
    usePostHog: () => ({ trackEvent: mocks.trackEvent })
}));

vi.mock('#lib/hooks/useGlobalStorage.ts', () => ({
    useGlobalStorage: () => ({
        activePanel,
        setActivePanel: activePanel.set,
        getSelectedSampleIds: (collectionId: string) =>
            readable(mocks.selectedSampleIdsByCollection[collectionId] ?? new Set<string>()),
        selectedSampleAnnotationCropIds: readable(mocks.selectedSampleAnnotationCropIds),
        getSelectAllSnapshot: (collectionId: string) =>
            readable(mocks.selectAllSnapshotByCollection[collectionId] ?? null),
        getSelectAllAnnotationSnapshot: (collectionId: string) =>
            readable(mocks.selectAllAnnotationSnapshotByCollection[collectionId] ?? null)
    })
}));

vi.mock('svelte-sonner', () => ({
    toast: {
        error: vi.fn(),
        success: vi.fn()
    }
}));

vi.mock('#lib/hooks/useAuth/useAuth.ts', () => ({
    default: vi.fn()
}));

const sampleTag: TagView = {
    tag_id: 'tag-1',
    name: 'Vehicle',
    created_at: new Date('2024-01-01T00:00:00.000Z'),
    updated_at: new Date('2024-01-01T00:00:00.000Z')
};

const mockRequest = new Request('http://localhost/api/test');
const mockResponse = new Response(null, { status: 200 });

describe('TagsMenu', () => {
    beforeEach(() => {
        activePanel.set('none');
        vi.clearAllMocks();
        vi.mocked(useAuth).mockReturnValue({
            user: undefined,
            token: undefined,
            isAuthenticated: false
        });
        mocks.tags = [sampleTag];
        mocks.tagsSelected = new Set<string>();
        mocks.selectedSampleIdsByCollection = {};
        mocks.selectedSampleAnnotationCropIds = {};
        mocks.selectAllSnapshotByCollection = {};
        mocks.selectAllAnnotationSnapshotByCollection = {};
        vi.mocked(addSampleIdsToTagId).mockResolvedValue({
            data: true,
            error: undefined,
            request: mockRequest,
            response: mockResponse
        });
        vi.mocked(addSamplesToTagByFilter).mockResolvedValue({
            data: true,
            error: undefined,
            request: mockRequest,
            response: mockResponse
        });
        vi.mocked(createTag).mockResolvedValue({
            data: {
                tag_id: 'created-tag-id',
                name: 'Created Tag',
                created_at: new Date('2024-01-03T00:00:00.000Z'),
                updated_at: new Date('2024-01-03T00:00:00.000Z')
            },
            error: undefined,
            request: mockRequest,
            response: mockResponse
        });
        vi.mocked(deleteTag).mockResolvedValue({
            data: {
                status: 'deleted'
            },
            error: undefined,
            request: mockRequest,
            response: mockResponse
        });
        vi.mocked(renameTag).mockResolvedValue({
            data: {
                ...sampleTag,
                name: 'Renamed Vehicle'
            },
            error: undefined,
            request: mockRequest,
            response: mockResponse
        });
    });

    async function pickExistingTag(query: string, optionLabel: string) {
        const input = screen.getByPlaceholderText('Assign tag to selection');
        await fireEvent.focus(input);
        await fireEvent.input(input, { target: { value: query } });
        await fireEvent.click(screen.getByRole('button', { name: optionLabel }));
    }

    it('filters to one tag and opens sampling', async () => {
        mocks.tagsSelected.add('other');
        render(TagsMenu, { collection_id: 'c', gridType: 'images', supportsSampling: true });
        await fireEvent.click(screen.getByTestId('tag-actions-trigger-tag-1'));
        await fireEvent.click(
            await screen.findByRole('button', { name: 'Filter to this tag and sample' })
        );
        expect(mocks.tagsSelected).toEqual(new Set(['tag-1']));
        expect(get(activePanel)).toBe('sampling');
        expect(mocks.trackEvent).toHaveBeenCalledWith('tool_panel_opened', {
            collection_id: 'c',
            panel_type: 'sampling',
            trigger: 'tag_menu'
        });
    });

    it('shows the tag search for a single tag', () => {
        render(TagsMenu, {
            props: {
                collection_id: 'collection-1',
                gridType: 'images'
            }
        });

        expect(screen.getByPlaceholderText('Search tags…')).toBeVisible();
        expect(screen.getByTestId('tags-menu-item')).toBeVisible();
        expect(screen.getByTestId('tags-menu-name')).toHaveTextContent('Vehicle');
    });

    it('toggles a tag from its row', async () => {
        render(TagsMenu, {
            props: {
                collection_id: 'collection-1',
                gridType: 'images'
            }
        });

        await fireEvent.click(screen.getByRole('checkbox', { name: 'Vehicle' }));

        expect(mocks.tagSelectionToggle).toHaveBeenCalledWith('tag-1');
    });

    it('selects all tags and clears the selection', async () => {
        mocks.tags = [sampleTag, { ...sampleTag, tag_id: 'tag-2', name: 'Person' }];
        mocks.tagsSelected = new Set(['tag-1']);

        render(TagsMenu, {
            props: {
                collection_id: 'collection-1',
                gridType: 'images'
            }
        });

        await fireEvent.click(screen.getByRole('button', { name: 'Select all' }));
        expect(mocks.setTagsSelected).toHaveBeenCalledWith(['tag-1', 'tag-2']);

        await fireEvent.click(screen.getByRole('button', { name: 'Clear' }));
        expect(mocks.setTagsSelected).toHaveBeenCalledWith([]);
    });

    it('shows an empty message without tags', () => {
        mocks.tags = [];

        render(TagsMenu, {
            props: {
                collection_id: 'collection-1',
                gridType: 'images'
            }
        });

        expect(screen.getByText('No tags yet')).toBeVisible();
    });

    it('assigns an existing tag to the selected samples', async () => {
        mocks.selectedSampleIdsByCollection = {
            'collection-1': new Set(['sample-1', 'sample-2'])
        };

        render(TagsMenu, {
            props: {
                collection_id: 'collection-1',
                gridType: 'images'
            }
        });

        await pickExistingTag('veh', 'Vehicle');

        await waitFor(() => {
            expect(addSampleIdsToTagId).toHaveBeenCalledWith({
                path: {
                    collection_id: 'collection-1',
                    tag_id: 'tag-1'
                },
                body: {
                    sample_ids: ['sample-1', 'sample-2']
                }
            });
        });

        expect(createTag).not.toHaveBeenCalled();
        expect(mocks.loadTags).toHaveBeenCalled();
        expect(mocks.invalidateGridQueries).toHaveBeenCalledWith('collection-1');
    });

    it('hides the assign input when allowAssign is false', () => {
        render(TagsMenu, {
            props: {
                collection_id: 'collection-1',
                gridType: 'captions',
                allowAssign: false
            }
        });

        expect(screen.queryByPlaceholderText('Assign tag to selection')).not.toBeInTheDocument();
    });

    it('tags by filter when the selection is an unmodified select-all', async () => {
        mocks.selectedSampleIdsByCollection = {
            'collection-1': new Set(['sample-1', 'sample-2'])
        };
        mocks.selectAllSnapshotByCollection = {
            'collection-1': { filter: { filter_type: 'image' }, size: 2 }
        };

        render(TagsMenu, {
            props: {
                collection_id: 'collection-1',
                gridType: 'images'
            }
        });

        await pickExistingTag('veh', 'Vehicle');

        await waitFor(() => {
            expect(addSamplesToTagByFilter).toHaveBeenCalledWith({
                path: {
                    collection_id: 'collection-1',
                    tag_id: 'tag-1'
                },
                body: {
                    filter: { filter_type: 'image' }
                }
            });
        });

        expect(addSampleIdsToTagId).not.toHaveBeenCalled();
        expect(mocks.loadTags).toHaveBeenCalled();
    });

    it('tags by the annotation filter when the annotation select-all is unmodified', async () => {
        mocks.tags = [sampleTag];
        mocks.selectedSampleAnnotationCropIds = {
            'collection-1': new Set(['annotation-1', 'annotation-2'])
        };
        mocks.selectAllAnnotationSnapshotByCollection = {
            'collection-1': { filter: { filter_type: 'annotations' }, size: 2 }
        };

        render(TagsMenu, {
            props: {
                collection_id: 'collection-1',
                gridType: 'annotations'
            }
        });

        await pickExistingTag('veh', 'Vehicle');

        await waitFor(() => {
            expect(addSamplesToTagByFilter).toHaveBeenCalledWith({
                path: {
                    collection_id: 'collection-1',
                    tag_id: 'tag-1'
                },
                body: {
                    filter: { filter_type: 'annotations' }
                }
            });
        });

        expect(addSampleIdsToTagId).not.toHaveBeenCalled();
    });

    it('falls back to the ID path when the snapshot size no longer matches', async () => {
        mocks.selectedSampleIdsByCollection = {
            'collection-1': new Set(['sample-1', 'sample-2'])
        };
        mocks.selectAllSnapshotByCollection = {
            'collection-1': { filter: { filter_type: 'image' }, size: 5 }
        };

        render(TagsMenu, {
            props: {
                collection_id: 'collection-1',
                gridType: 'images'
            }
        });

        await pickExistingTag('veh', 'Vehicle');

        await waitFor(() => {
            expect(addSampleIdsToTagId).toHaveBeenCalledWith({
                path: {
                    collection_id: 'collection-1',
                    tag_id: 'tag-1'
                },
                body: {
                    sample_ids: ['sample-1', 'sample-2']
                }
            });
        });

        expect(addSamplesToTagByFilter).not.toHaveBeenCalled();
    });

    async function createNewTag(name: string) {
        const input = screen.getByPlaceholderText('Assign tag to selection');
        await fireEvent.focus(input);
        await fireEvent.input(input, { target: { value: name } });
        await fireEvent.keyDown(input, { key: 'Enter' });
    }

    it('creates an annotation tag with the selected annotations in one request', async () => {
        mocks.tags = [];
        mocks.selectedSampleAnnotationCropIds = {
            'collection-1': new Set(['annotation-1', 'annotation-2'])
        };
        render(TagsMenu, { collection_id: 'collection-1', gridType: 'annotations' });

        await createNewTag('New Annotation Tag');

        await waitFor(() => expect(mocks.loadTags).toHaveBeenCalled());
        expect(createTag).toHaveBeenCalledExactlyOnceWith({
            path: { collection_id: 'collection-1' },
            body: { name: 'New Annotation Tag', sample_ids: ['annotation-1', 'annotation-2'] }
        });
        expect(addSampleIdsToTagId).not.toHaveBeenCalled();
    });

    it('creates a tag by filter when the selection is an unmodified select-all', async () => {
        mocks.selectedSampleIdsByCollection = {
            'collection-1': new Set(['sample-1', 'sample-2'])
        };
        mocks.selectAllSnapshotByCollection = {
            'collection-1': { filter: { filter_type: 'image' }, size: 2 }
        };
        vi.mocked(createTagWithSamplesByFilter).mockResolvedValue({
            data: sampleTag,
            error: undefined,
            request: mockRequest,
            response: mockResponse
        });
        render(TagsMenu, { collection_id: 'collection-1', gridType: 'images' });

        await createNewTag('All');

        await waitFor(() => expect(mocks.loadTags).toHaveBeenCalled());
        expect(createTagWithSamplesByFilter).toHaveBeenCalledExactlyOnceWith({
            path: { collection_id: 'collection-1' },
            body: { name: 'All', filter: { filter_type: 'image' } }
        });
        expect(createTag).not.toHaveBeenCalled();
    });

    it('shows a toast when the server refuses the new tag', async () => {
        mocks.selectedSampleIdsByCollection = { 'collection-1': new Set(['sample-1']) };
        vi.mocked(createTag).mockResolvedValue({
            data: undefined,
            error: { error: 'You may not change these samples.' },
            request: mockRequest,
            response: new Response(null, { status: 403 })
        } as unknown as Awaited<ReturnType<typeof createTag>>);
        render(TagsMenu, { collection_id: 'collection-1', gridType: 'images' });

        await createNewTag('New');

        await waitFor(() =>
            expect(toast.error).toHaveBeenCalledWith('Failed to create tag. Please try again.')
        );
        expect(mocks.loadTags).not.toHaveBeenCalled();
    });

    it('disables tag assignment when no samples are selected', () => {
        render(TagsMenu, {
            props: {
                collection_id: 'collection-1',
                gridType: 'images'
            }
        });

        expect(screen.getByPlaceholderText('Assign tag to selection')).toBeDisabled();
    });

    it('keeps tag filters but hides tag mutations for viewers', () => {
        vi.mocked(useAuth).mockReturnValue({
            user: { username: 'viewer', email: 'viewer@example.com', role: 'viewer' },
            token: 'viewer-token',
            isAuthenticated: true
        });

        render(TagsMenu, {
            props: {
                collection_id: 'collection-1',
                gridType: 'images'
            }
        });

        expect(screen.getByText('Vehicle')).toBeVisible();
        expect(screen.queryByPlaceholderText('Assign tag to selection')).not.toBeInTheDocument();
        expect(screen.queryByTestId('tag-actions-trigger-tag-1')).not.toBeInTheDocument();
    });

    it('lets labelers manage tags without offering sampling', async () => {
        vi.mocked(useAuth).mockReturnValue({
            user: { username: 'labeler', email: 'labeler@example.com', role: 'labeler' },
            token: 'labeler-token',
            isAuthenticated: true
        });

        render(TagsMenu, {
            props: {
                collection_id: 'collection-1',
                gridType: 'images'
            }
        });

        expect(screen.getByPlaceholderText('Assign tag to selection')).toBeVisible();
        expect(screen.getByTestId('tag-actions-trigger-tag-1')).toBeVisible();
        await fireEvent.click(screen.getByTestId('tag-actions-trigger-tag-1'));
        expect(await screen.findByRole('button', { name: 'Rename tag' })).toBeVisible();
        expect(screen.queryByText('Filter to this tag and sample')).not.toBeInTheDocument();
    });

    it('shows a toast when tag assignment throws unexpectedly', async () => {
        mocks.selectedSampleIdsByCollection = {
            'collection-1': new Set(['sample-1'])
        };
        const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
        vi.mocked(addSampleIdsToTagId).mockRejectedValue(new Error('network error'));

        render(TagsMenu, {
            props: {
                collection_id: 'collection-1',
                gridType: 'images'
            }
        });

        await pickExistingTag('veh', 'Vehicle');

        await waitFor(() => {
            expect(toast.error).toHaveBeenCalledWith('Failed to assign tag. Please try again.');
        });

        expect(mocks.loadTags).not.toHaveBeenCalled();
        consoleErrorSpy.mockRestore();
    });

    it('deletes a tag from the sidebar actions menu', async () => {
        render(TagsMenu, {
            props: {
                collection_id: 'collection-1',
                gridType: 'images'
            }
        });

        await fireEvent.click(screen.getByTestId('tag-actions-trigger-tag-1'));
        await fireEvent.click(await screen.findByTestId('delete-tag-tag-1'));

        await waitFor(() => {
            expect(deleteTag).toHaveBeenCalledWith({
                path: {
                    collection_id: 'collection-1',
                    tag_id: 'tag-1'
                }
            });
        });

        expect(mocks.clearTagSelected).toHaveBeenCalledWith('tag-1');
        expect(mocks.loadTags).toHaveBeenCalled();
        expect(mocks.invalidateGridQueries).toHaveBeenCalledWith('collection-1');
        expect(toast.success).toHaveBeenCalledWith('Tag deleted successfully');
    });

    it('shows a toast when deleting a tag fails', async () => {
        vi.mocked(deleteTag).mockRejectedValue(new Error('network error'));

        render(TagsMenu, {
            props: {
                collection_id: 'collection-1',
                gridType: 'images'
            }
        });

        await fireEvent.click(screen.getByTestId('tag-actions-trigger-tag-1'));
        await fireEvent.click(await screen.findByTestId('delete-tag-tag-1'));

        await waitFor(() => {
            expect(toast.error).toHaveBeenCalledWith('Failed to delete tag. Please try again.');
        });

        expect(mocks.clearTagSelected).not.toHaveBeenCalled();
        expect(mocks.loadTags).not.toHaveBeenCalled();
    });

    it('renames a tag from the inline row edit via tick button', async () => {
        render(TagsMenu, {
            props: {
                collection_id: 'collection-1',
                gridType: 'images'
            }
        });

        await fireEvent.click(screen.getByTestId('tag-actions-trigger-tag-1'));
        await fireEvent.click(await screen.findByTestId('rename-tag-tag-1'));

        expect(await screen.findByTestId('rename-tag-form-tag-1')).toBeVisible();
        const input = screen.getByTestId('rename-tag-input-tag-1') as HTMLInputElement;
        expect(input).toHaveValue('Vehicle');
        await waitFor(() => {
            expect(document.activeElement).toBe(input);
            expect(input.selectionStart).toBe(0);
            expect(input.selectionEnd).toBe('Vehicle'.length);
        });
        expect(screen.queryByTestId('rename-tag-tag-1')).not.toBeInTheDocument();

        await fireEvent.input(input, { target: { value: '  Renamed Vehicle  ' } });
        await fireEvent.click(screen.getByTestId('save-tag-rename-tag-1'));

        await waitFor(() => {
            expect(renameTag).toHaveBeenCalledWith({
                path: {
                    collection_id: 'collection-1',
                    tag_id: 'tag-1'
                },
                body: {
                    name: 'Renamed Vehicle'
                }
            });
            expect(mocks.loadTags).toHaveBeenCalled();
            expect(mocks.invalidateGridQueries).toHaveBeenCalledWith('collection-1');
            expect(mocks.clearTagSelected).not.toHaveBeenCalled();
            expect(screen.queryByTestId('rename-tag-form-tag-1')).not.toBeInTheDocument();
            expect(toast.success).not.toHaveBeenCalled();
        });
    });

    async function openRenameInput() {
        await fireEvent.click(screen.getByTestId('tag-actions-trigger-tag-1'));
        await fireEvent.click(await screen.findByTestId('rename-tag-tag-1'));
        return screen.findByTestId('rename-tag-input-tag-1');
    }

    it('saves the new tag name with Enter', async () => {
        render(TagsMenu, { collection_id: 'collection-1', gridType: 'images' });
        const input = await openRenameInput();

        await fireEvent.input(input, { target: { value: 'Renamed Vehicle' } });
        await fireEvent.keyDown(input, { key: 'Enter' });

        await waitFor(() => expect(input).not.toBeInTheDocument());
        expect(renameTag).toHaveBeenCalledExactlyOnceWith({
            path: { collection_id: 'collection-1', tag_id: 'tag-1' },
            body: { name: 'Renamed Vehicle' }
        });
    });

    it('does not save an unchanged tag name with Enter', async () => {
        render(TagsMenu, { collection_id: 'collection-1', gridType: 'images' });
        const input = await openRenameInput();

        await fireEvent.keyDown(input, { key: 'Enter' });

        expect(renameTag).not.toHaveBeenCalled();
        expect(input).toBeVisible();
    });

    it('cancels the rename with Escape', async () => {
        render(TagsMenu, { collection_id: 'collection-1', gridType: 'images' });
        const input = await openRenameInput();

        await fireEvent.input(input, { target: { value: 'Renamed Vehicle' } });
        await fireEvent.keyDown(input, { key: 'Escape' });

        await waitFor(() => expect(input).not.toBeInTheDocument());
        expect(renameTag).not.toHaveBeenCalled();
        expect(screen.getByTestId('tags-menu-name')).toHaveTextContent('Vehicle');
    });

    it('shows a toast when renaming a tag fails', async () => {
        vi.mocked(renameTag).mockRejectedValue(new Error('network error'));

        render(TagsMenu, {
            props: {
                collection_id: 'collection-1',
                gridType: 'images'
            }
        });

        await fireEvent.click(screen.getByTestId('tag-actions-trigger-tag-1'));
        await fireEvent.click(await screen.findByTestId('rename-tag-tag-1'));

        const input = await screen.findByTestId('rename-tag-input-tag-1');
        await fireEvent.input(input, { target: { value: 'Renamed Vehicle' } });
        await fireEvent.click(screen.getByTestId('save-tag-rename-tag-1'));

        await waitFor(() => {
            expect(toast.error).toHaveBeenCalledWith('Failed to rename tag. Please try again.');
        });

        expect(screen.getByTestId('rename-tag-form-tag-1')).toBeVisible();
        expect(mocks.loadTags).not.toHaveBeenCalled();
    });

    it('does not toggle the checkbox when opening the tag actions menu', async () => {
        render(TagsMenu, {
            props: {
                collection_id: 'collection-1',
                gridType: 'images'
            }
        });

        await fireEvent.click(screen.getByTestId('tag-actions-trigger-tag-1'));

        expect(mocks.tagSelectionToggle).not.toHaveBeenCalled();
    });
});
