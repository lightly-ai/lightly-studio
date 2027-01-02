import { fireEvent, render, screen } from '@testing-library/svelte';
import { get, readable } from 'svelte/store';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { page } from '$app/state';
import type { SampleView } from '#lib/api/lightly_studio_local/index.ts';
import { useGlobalStorage } from '#lib/hooks/index.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import Captions from './Captions.svelte';

const mocks = vi.hoisted(() => ({
    tagsSelected: new Set<string>(),
    getSamplesParams: undefined as
        | (() => { body: { filters: Record<string, unknown> } })
        | undefined,
    metadataFilters: [{ name: 'width', min: 1, max: 2 }],
    pages: [] as { total_count: number; total_caption_count: number }[],
    samples: [] as SampleView[],
    isPending: false,
    hasNextPage: false,
    isFetchingNextPage: false,
    loadMore: vi.fn()
}));

vi.mock('$app/state', () => import('#lib/testing/mockPage.test.svelte'));
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    readCollection: vi.fn().mockResolvedValue({
        data: { collection_id: 'captions-id', parent_collection_id: 'parent-id' }
    })
}));

vi.mock('#lib/hooks/index.ts', async () => {
    const actual =
        await vi.importActual<typeof import('#lib/hooks/index.ts')>('#lib/hooks/index.ts');
    return {
        ...actual,
        useSamplesInfinite: (getParams: () => { body: { filters: Record<string, unknown> } }) => {
            mocks.getSamplesParams = getParams;
            return {
                data: readable(mocks.samples),
                query: {
                    isPending: mocks.isPending,
                    isSuccess: mocks.pages.length > 0,
                    data: { pages: mocks.pages },
                    hasNextPage: mocks.hasNextPage,
                    isFetchingNextPage: mocks.isFetchingNextPage
                },
                loadMore: mocks.loadMore,
                refresh: vi.fn()
            };
        },
        useTags: () => ({ tagsSelected: readable(mocks.tagsSelected) }),
        useMetadataFilters: () => ({
            metadataValues: readable({}),
            categoricalMetadataValues: readable({})
        }),
        createMetadataFilters: () => mocks.metadataFilters
    };
});

/** Reports each observed element as visible at once. */
class VisibleIntersectionObserver {
    constructor(private readonly callback: IntersectionObserverCallback) {}

    observe() {
        this.callback(
            [{ isIntersecting: true } as IntersectionObserverEntry],
            this as unknown as IntersectionObserver
        );
    }

    disconnect() {}
}

const createSample = (sampleId: string, captionText: string) =>
    ({
        sample_id: sampleId,
        captions: [
            {
                sample_id: `${sampleId}-caption`,
                parent_sample_id: sampleId,
                text: captionText
            }
        ]
    }) as SampleView;

const renderCaptions = () => {
    mocks.getSamplesParams = undefined;
    render(QueryHarness, {
        component: Captions as never,
        childProps: { collectionId: 'captions-id' }
    });
    return mocks.getSamplesParams!().body.filters;
};

describe('Captions', () => {
    beforeEach(() => {
        mocks.tagsSelected = new Set();
        mocks.pages = [];
        mocks.samples = [];
        mocks.isPending = false;
        mocks.hasNextPage = false;
        mocks.isFetchingNextPage = false;
        mocks.loadMore.mockReset();
    });

    it('queries captions of the parent collection with the selected tags and metadata filters', () => {
        mocks.tagsSelected = new Set(['tag-1', 'tag-2']);

        const filters = renderCaptions();

        expect(filters).toEqual({
            has_captions: true,
            tag_ids: ['tag-1', 'tag-2'],
            metadata_filters: mocks.metadataFilters
        });
    });

    it('omits tag_ids when no tag is selected', () => {
        const filters = renderCaptions();

        expect(filters.tag_ids).toBeUndefined();
    });

    it('reports the samples and captions matched by the filters for the footer', () => {
        mocks.pages = [{ total_count: 2, total_caption_count: 3 }];

        renderCaptions();

        const { filteredSampleCount, filteredCaptionCount } = useGlobalStorage();
        expect(get(filteredSampleCount)).toBe(2);
        expect(get(filteredCaptionCount)).toBe(3);
    });

    it('shows a loading message while the first page loads', () => {
        mocks.isPending = true;

        renderCaptions();

        expect(screen.getByText('Loading samples...')).toBeInTheDocument();
    });

    describe('with loaded samples', () => {
        const { setIsEditingMode, isEditingMode } = useGlobalStorage();

        beforeEach(() => {
            page.data = { globalStorage: { isEditingMode } } as unknown as typeof page.data;
            mocks.pages = [{ total_count: 2, total_caption_count: 2 }];
            mocks.samples = [createSample('sample-1', 'a cat'), createSample('sample-2', 'a dog')];
            vi.stubGlobal('IntersectionObserver', VisibleIntersectionObserver);
            // The virtual list renders only the rows that fit, and jsdom has no layout.
            vi.spyOn(HTMLElement.prototype, 'offsetHeight', 'get').mockReturnValue(1000);
            Element.prototype.scrollTo = vi.fn();
        });

        afterEach(() => {
            setIsEditingMode(false);
            vi.restoreAllMocks();
        });

        it('shows one row for each sample', () => {
            renderCaptions();

            expect(screen.getAllByTestId('caption-grid-item')).toHaveLength(2);
            expect(screen.getByText('a cat')).toBeInTheDocument();
            expect(screen.getByText('a dog')).toBeInTheDocument();
        });

        it('loads more samples when the end of the list is visible', () => {
            mocks.hasNextPage = true;

            renderCaptions();

            expect(mocks.loadMore).toHaveBeenCalled();
        });

        it.each([
            { state: 'there is no next page', hasNextPage: false, isFetchingNextPage: false },
            { state: 'the next page loads', hasNextPage: true, isFetchingNextPage: true }
        ])('does not load more samples when $state', ({ hasNextPage, isFetchingNextPage }) => {
            mocks.hasNextPage = hasNextPage;
            mocks.isFetchingNextPage = isFetchingNextPage;

            renderCaptions();

            expect(mocks.loadMore).not.toHaveBeenCalled();
        });

        it('allows only one open caption draft at a time', async () => {
            setIsEditingMode(true);
            renderCaptions();

            await fireEvent.click(screen.getAllByTestId('add-caption-button')[0]);

            expect(screen.getAllByTestId('new-caption-input')).toHaveLength(1);
            expect(screen.getByTestId('add-caption-button')).toBeDisabled();

            await fireEvent.click(screen.getByTestId('cancel-new-caption-button'));

            const addButtons = screen.getAllByTestId('add-caption-button');
            expect(addButtons).toHaveLength(2);
            addButtons.forEach((button) => expect(button).toBeEnabled());
        });
    });
});
