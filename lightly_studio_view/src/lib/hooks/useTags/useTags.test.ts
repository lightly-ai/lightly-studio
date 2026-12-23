const { trackEvent } = vi.hoisted(() => ({ trackEvent: vi.fn() }));
vi.mock('#lib/hooks/index.ts', () => ({
    usePostHog: () => ({ trackEvent })
}));

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { useTags } from './useTags';
import { get } from 'svelte/store';
import type { TagView } from '#lib/services/types.ts';
import * as lightly_studio_local from '#lib/api/lightly_studio_local/index.ts';
import { waitFor } from '@testing-library/svelte';
import { useGlobalStorage } from '../useGlobalStorage';

type QueryResult = {
    data: TagView[] | null;
    isLoading: boolean;
    error: Error | null;
};

const mockTags: TagView[] = [
    { tag_id: '1', name: 'Tag 1', description: 'Description 1' },
    { tag_id: '2', name: 'Tag 2', description: 'Description 2' },
    { tag_id: '3', name: 'Tag 3', description: 'Description 3' }
];

describe('useTags Hook', () => {
    const setup = (
        result: QueryResult = {
            data: mockTags,
            isLoading: false,
            error: null
        }
    ) => {
        return vi.spyOn(lightly_studio_local, 'readTags').mockResolvedValue({
            ...result,
            error: undefined
        });
    };

    beforeEach(() => {
        // Reset all mocks before each test
        vi.clearAllMocks();
        vi.resetAllMocks();
        setup();
        trackEvent.mockClear();

        const { tags } = useGlobalStorage();
        tags.set({});
    });

    it('should initialize with empty selected tags', () => {
        const { tagsSelected } = useTags({ collection_id: '123' });
        expect(get(tagsSelected).size).toBe(0);
    });

    it('should return all tags of the collection', async () => {
        const { tags } = useTags({ collection_id: '123' });

        await waitFor(() => expect(get(tags)).toEqual(mockTags));
    });

    it('should toggle tag selection', () => {
        const { tagsSelected, tagSelectionToggle } = useTags({ collection_id: '123' });

        // Toggle tag on
        tagSelectionToggle('1');
        expect(get(tagsSelected).has('1')).toBe(true);

        // Toggle same tag off
        tagSelectionToggle('1');
        expect(get(tagsSelected).has('1')).toBe(false);
    });

    it('should handle loading state', () => {
        // Mock loading state
        setup({ data: null, isLoading: true, error: null });

        const { isLoading, tags } = useTags({ collection_id: 'loading-collection' });

        expect(get(isLoading)).toBe(true);
        expect(get(tags)).toEqual([]);
    });

    it('recovers from an error when tags load on retry', async () => {
        const testError = new Error('Test error');

        // Mock error state
        vi.spyOn(lightly_studio_local, 'readTags').mockRejectedValueOnce(testError);

        const { error, tags, loadTags } = useTags({ collection_id: 'error-collection' });

        expect(get(tags)).toEqual([]);

        await waitFor(() => {
            expect(get(error)).toEqual(testError);
        });
        await loadTags();
        expect(get(error)).toBeNull();
        expect(get(tags)).toEqual(mockTags);
    });

    it('loads the tags of all pages', async () => {
        const toTags = (count: number, start: number): TagView[] =>
            Array.from({ length: count }, (_, index) => ({
                tag_id: `${start + index}`,
                name: `Tag ${start + index}`,
                description: ''
            }));
        const readTagsSpy = vi
            .spyOn(lightly_studio_local, 'readTags')
            .mockResolvedValueOnce({ data: toTags(100, 0), error: undefined })
            .mockResolvedValueOnce({ data: toTags(5, 100), error: undefined });

        const { tags } = useTags({ collection_id: 'many-tags-collection' });

        await waitFor(() => expect(get(tags)).toHaveLength(105));
        expect(readTagsSpy).toHaveBeenCalledTimes(2);
        expect(readTagsSpy).toHaveBeenLastCalledWith(
            expect.objectContaining({ query: { offset: 100, limit: 100 } })
        );
    });

    it('keeps no tags when a later page fails', async () => {
        const testError = new Error('Page error');
        vi.spyOn(lightly_studio_local, 'readTags')
            .mockResolvedValueOnce({
                data: Array.from({ length: 100 }, (_, index) => ({
                    tag_id: `${index}`,
                    name: `Tag ${index}`,
                    description: ''
                })),
                error: undefined
            })
            .mockResolvedValueOnce({ data: undefined, error: testError });

        const { error, tags } = useTags({ collection_id: 'failing-page-collection' });

        await waitFor(() => expect(get(error)).toEqual(testError));
        expect(get(tags)).toEqual([]);
    });

    it('should call createQuery with correct parameters', () => {
        const collection_id = '123';
        const createQuery = setup();
        useTags({ collection_id });

        expect(createQuery).toHaveBeenCalledWith({
            path: {
                collection_id
            },
            query: { offset: 0, limit: 100 }
        });
    });

    it('should handle multiple tag selections', () => {
        const { tagsSelected, tagSelectionToggle, clearTagsSelected } = useTags({
            collection_id: '123'
        });
        clearTagsSelected();
        tagSelectionToggle('1');
        tagSelectionToggle('2');

        const selected = get(tagsSelected);
        expect(selected.size).toBe(2);
        expect(selected.has('1')).toBe(true);
        expect(selected.has('2')).toBe(true);
    });

    it('should maintain separate tag selections for different collections', () => {
        const {
            tagsSelected: tags1Selected,
            tagSelectionToggle: toggle1,
            clearTagsSelected: clear1
        } = useTags({
            collection_id: 'collection1'
        });
        const {
            tagsSelected: tags2Selected,
            tagSelectionToggle: toggle2,
            clearTagsSelected: clear2
        } = useTags({
            collection_id: 'collection2'
        });

        clear1();
        clear2();

        // Select tag '1' in collection1
        toggle1('1');
        expect(get(tags1Selected).has('1')).toBe(true);
        expect(get(tags2Selected).has('1')).toBe(false);

        // Select tag '2' in collection2
        toggle2('2');
        expect(get(tags1Selected).has('1')).toBe(true);
        expect(get(tags1Selected).has('2')).toBe(false);
        expect(get(tags2Selected).has('2')).toBe(true);
        expect(get(tags2Selected).has('1')).toBe(false);
    });

    it('should clear tags selected for specific collection only', () => {
        const {
            tagsSelected: tags1Selected,
            tagSelectionToggle: toggle1,
            clearTagsSelected: clear1
        } = useTags({
            collection_id: 'collection1'
        });
        const { tagsSelected: tags2Selected, tagSelectionToggle: toggle2 } = useTags({
            collection_id: 'collection2'
        });

        toggle1('1');
        toggle1('2');
        toggle2('3');

        clear1();

        expect(get(tags1Selected).size).toBe(0);
        expect(get(tags2Selected).has('3')).toBe(true);
    });

    it('should clear a single selected tag for a collection', () => {
        const { tagsSelected, tagSelectionToggle, clearTagSelected } = useTags({
            collection_id: 'collection1'
        });

        tagSelectionToggle('1');
        tagSelectionToggle('2');
        clearTagSelected('1');

        expect(get(tagsSelected).has('1')).toBe(false);
        expect(get(tagsSelected).has('2')).toBe(true);
    });

    it('should replace the tag selection', () => {
        const { tagsSelected, tagSelectionToggle, setTagsSelected } = useTags({
            collection_id: 'collection1'
        });

        tagSelectionToggle('1');
        setTagsSelected(['2', '3']);

        expect(get(tagsSelected)).toEqual(new Set(['2', '3']));
    });

    it('filters to one tag without tracking individual toggles for a shortcut', () => {
        const { tagsSelected, setTagsSelected, filterToTag } = useTags({
            collection_id: 'shortcut'
        });
        setTagsSelected(['1', '2']);
        trackEvent.mockClear();
        filterToTag('3');
        expect(get(tagsSelected)).toEqual(new Set(['3']));
        expect(trackEvent).not.toHaveBeenCalled();
    });

    it('fires grid_filter_toggled for each tag changed by setTagsSelected', async () => {
        const { setTagsSelected, tagSelectionToggle, clearTagsSelected, tags } = useTags({
            collection_id: '123'
        });
        clearTagsSelected();
        await waitFor(() => expect(get(tags)).toEqual(mockTags));
        tagSelectionToggle('1');
        trackEvent.mockClear();

        setTagsSelected(['2']);

        expect(trackEvent).toHaveBeenCalledTimes(2);
        expect(trackEvent).toHaveBeenCalledWith('grid_filter_toggled', {
            collection_id: '123',
            filter_type: 'tag',
            filter_value: 'Tag 2',
            action: 'selected',
            active_count: 1
        });
        expect(trackEvent).toHaveBeenCalledWith('grid_filter_toggled', {
            collection_id: '123',
            filter_type: 'tag',
            filter_value: 'Tag 1',
            action: 'unselected',
            active_count: 1
        });
    });

    it('does not fire grid_filter_toggled when clearing all tags', () => {
        const { tagSelectionToggle, clearTagsSelected } = useTags({ collection_id: '123' });
        tagSelectionToggle('1');
        trackEvent.mockClear();

        clearTagsSelected();

        expect(trackEvent).not.toHaveBeenCalled();
    });

    it('should toggle tags independently across collections', () => {
        const { tagsSelected: tags1Selected, tagSelectionToggle: toggle1 } = useTags({
            collection_id: 'collection1'
        });
        const { tagsSelected: tags2Selected, tagSelectionToggle: toggle2 } = useTags({
            collection_id: 'collection2'
        });

        // Toggle same tag ID in different collections
        toggle1('1');
        toggle2('1');

        expect(get(tags1Selected).has('1')).toBe(true);
        expect(get(tags2Selected).has('1')).toBe(true);

        // Toggle off in collection1 only
        toggle1('1');

        expect(get(tags1Selected).has('1')).toBe(false);
        expect(get(tags2Selected).has('1')).toBe(true);
    });

    it('should persist selections when creating multiple instances for same collection', () => {
        const { tagSelectionToggle: toggle1, clearTagsSelected } = useTags({
            collection_id: 'persist-collection'
        });
        const { tagsSelected: tags1SelectedAgain } = useTags({
            collection_id: 'persist-collection'
        });

        clearTagsSelected();
        toggle1('1');
        toggle1('2');

        expect(get(tags1SelectedAgain).has('1')).toBe(true);
        expect(get(tags1SelectedAgain).has('2')).toBe(true);
        expect(get(tags1SelectedAgain).size).toBe(2);
    });

    it('fires grid_filter_toggled with action selected when tag is not yet selected', async () => {
        const { tagSelectionToggle, clearTagsSelected, tags } = useTags({ collection_id: '123' });
        clearTagsSelected();
        await waitFor(() => expect(get(tags)).toEqual(mockTags));

        tagSelectionToggle('1');

        expect(trackEvent).toHaveBeenCalledWith('grid_filter_toggled', {
            collection_id: '123',
            filter_type: 'tag',
            filter_value: 'Tag 1',
            action: 'selected',
            active_count: 1
        });
    });

    it('fires grid_filter_toggled with action unselected when tag is already selected', async () => {
        const { tagSelectionToggle, clearTagsSelected, tags } = useTags({ collection_id: '123' });
        clearTagsSelected();
        await waitFor(() => expect(get(tags)).toEqual(mockTags));

        tagSelectionToggle('1');
        trackEvent.mockClear();
        tagSelectionToggle('1');

        expect(trackEvent).toHaveBeenCalledWith('grid_filter_toggled', {
            collection_id: '123',
            filter_type: 'tag',
            filter_value: 'Tag 1',
            action: 'unselected',
            active_count: 0
        });
    });

    it('uses tag_id as filter_value when tag is not found in loaded tags', () => {
        const { tagSelectionToggle, clearTagsSelected } = useTags({ collection_id: 'empty-col' });
        clearTagsSelected();

        tagSelectionToggle('unknown-id');

        expect(trackEvent).toHaveBeenCalledWith(
            'grid_filter_toggled',
            expect.objectContaining({
                filter_type: 'tag',
                filter_value: 'unknown-id',
                action: 'selected'
            })
        );
    });

    it('should prune stale selected tags after reloading tags', async () => {
        const readTagsSpy = vi
            .spyOn(lightly_studio_local, 'readTags')
            .mockResolvedValueOnce({
                data: mockTags,
                error: undefined
            })
            .mockResolvedValueOnce({
                data: [mockTags[0]],
                error: undefined
            });

        const { tagsSelected, tagSelectionToggle, loadTags, clearTagsSelected, isLoading } =
            useTags({
                collection_id: 'prune-collection'
            });

        clearTagsSelected();
        await waitFor(() => expect(readTagsSpy).toHaveBeenCalledTimes(1));
        await waitFor(() => expect(get(isLoading)).toBe(false));
        await waitFor(() => expect(get(tagsSelected).size).toBe(0));

        tagSelectionToggle('1');
        tagSelectionToggle('3');
        expect(get(tagsSelected).size).toBe(2);

        loadTags();

        await waitFor(() => {
            expect(get(tagsSelected).has('1')).toBe(true);
            expect(get(tagsSelected).has('3')).toBe(false);
        });
        expect(readTagsSpy).toHaveBeenCalledTimes(2);
    });
});
