import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import { tick } from 'svelte';
import { writable } from 'svelte/store';
import { MCAP_TILE_FIELD_GRID } from '#lib/components/TileFieldsMenu/index.ts';
import { GRID_PAGE_SIZE } from '#lib/constants.ts';
import type { SlotRegistry } from '#lib/extensions/index.ts';
import { registry } from '#lib/extensions/registry.ts';
import FakeGridItem from '#lib/extensions/SampleGridItemSlot/FakeGridItem.test.svelte';
import { useTileFields } from '#lib/hooks/index.ts';
import { TILE_FIELD_FILENAME } from '#lib/utils/index.ts';
import McapSequencesGridTestWrapper from './McapSequencesGridTestWrapper.test.svelte';

vi.mock('#lib/extensions/registry.ts', () => ({ registry: {} as SlotRegistry }));
vi.mock('#lib/hooks/useGlobalStorage.ts', () => ({
    useGlobalStorage: () => ({ sampleSize: writable({ width: 6, height: 200 }) })
}));

class MockResizeObserver {
    constructor(private callback: ResizeObserverCallback) {}

    observe(target: Element) {
        this.callback(
            [
                {
                    target,
                    contentRect: { width: 2000, height: 1000 } as DOMRectReadOnly,
                    borderBoxSize: [] as ReadonlyArray<ResizeObserverSize>,
                    contentBoxSize: [] as ReadonlyArray<ResizeObserverSize>,
                    devicePixelContentBoxSize: [] as ReadonlyArray<ResizeObserverSize>
                }
            ],
            this
        );
    }

    unobserve() {}
    disconnect() {}
}

class MockIntersectionObserver {
    constructor(private callback: IntersectionObserverCallback) {}

    observe(target: Element) {
        this.callback(
            [{ isIntersecting: true, target } as IntersectionObserverEntry],
            this as unknown as IntersectionObserver
        );
    }

    unobserve() {}
    disconnect() {}
    takeRecords() {
        return [];
    }
    get root() {
        return null;
    }
    get rootMargin() {
        return '';
    }
    get thresholds() {
        return [];
    }
}

describe('McapSequencesGrid', () => {
    const sequences = [
        { sampleId: 'sequence-1', fileName: 'recording.mcap', sampleCount: 5, sequenceFrame: null }
    ];
    const defaultProps = {
        collectionId: 'col-1',
        sequences,
        isLoading: false,
        isEmpty: false,
        isError: false,
        hasNextPage: false,
        isFetchingNextPage: false,
        onLoadMore: vi.fn(),
        onSequenceOpen: vi.fn()
    };

    beforeEach(() => {
        global.ResizeObserver = MockResizeObserver as unknown as typeof ResizeObserver;
        global.IntersectionObserver =
            MockIntersectionObserver as unknown as typeof IntersectionObserver;
        Element.prototype.scrollTo = vi.fn();
        vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(1000);
        useTileFields().tileFields.set({});
    });

    afterEach(() => vi.restoreAllMocks());

    it('renders the error state when isError is true', () => {
        render(McapSequencesGridTestWrapper, {
            props: { ...defaultProps, isError: true }
        });
        expect(screen.getByText('Something went wrong.')).toBeInTheDocument();
    });

    it('renders the loading and empty messages for their respective states', async () => {
        const { rerender } = render(McapSequencesGridTestWrapper, {
            props: { ...defaultProps, sequences: [], isLoading: true }
        });
        expect(screen.getByText('Loading sequences...')).toBeInTheDocument();

        await rerender({ ...defaultProps, sequences: [], isEmpty: true });
        expect(screen.getByText('No sequences found')).toBeInTheDocument();
    });

    it('opens the selected MCAP sequence', async () => {
        const onSequenceOpen = vi.fn();
        render(McapSequencesGridTestWrapper, { props: { ...defaultProps, onSequenceOpen } });

        await fireEvent.click(screen.getByRole('button', { name: 'View MCAP sequence 1' }));

        expect(onSequenceOpen).toHaveBeenCalledWith(sequences[0].sampleId);
    });

    it('loads another page when it is available', () => {
        const onLoadMore = vi.fn();
        render(McapSequencesGridTestWrapper, {
            props: { ...defaultProps, hasNextPage: true, onLoadMore }
        });

        expect(onLoadMore).toHaveBeenCalledOnce();
    });

    it('shows the filename only when it is ticked in "Show on thumbnails"', async () => {
        render(McapSequencesGridTestWrapper, { props: defaultProps });
        expect(screen.queryByTestId('mcap-sequence-file-name')).not.toBeInTheDocument();

        useTileFields().toggleTileField(
            'col-1',
            TILE_FIELD_FILENAME,
            MCAP_TILE_FIELD_GRID.defaultFieldIds
        );
        await tick();

        expect(screen.getByTestId('mcap-sequence-file-name')).toHaveTextContent('recording.mcap');
    });

    it('renders no slot when nothing is registered', () => {
        render(McapSequencesGridTestWrapper, { props: defaultProps });

        expect(screen.getByTestId('mcap-sequence-grid-item')).toBeInTheDocument();
        expect(screen.queryByTestId('sample-grid-item-slot')).not.toBeInTheDocument();
    });

    describe('with a component in the grid item slot', () => {
        const createSequences = (count: number) =>
            Array.from({ length: count }, (_, index) => ({
                ...sequences[0],
                sampleId: `sequence-${index}`
            }));
        const firstPage = createSequences(GRID_PAGE_SIZE);
        const twoPages = createSequences(GRID_PAGE_SIZE * 2);
        const joinIds = (page: typeof sequences) =>
            page.map((sequence) => sequence.sampleId).join(',');

        beforeEach(() => {
            registry['sample.grid.item'] = [FakeGridItem];
        });

        afterEach(() => {
            delete registry['sample.grid.item'];
        });

        it('renders the component on each card with the slot props', () => {
            render(McapSequencesGridTestWrapper, {
                props: { ...defaultProps, sequences: firstPage }
            });

            const items = screen.getAllByTestId('fake-grid-item');
            expect(items).toHaveLength(screen.getAllByTestId('mcap-sequence-grid-item').length);
            items.forEach((item, index) => {
                expect(item.textContent?.trim()).toBe(firstPage[index].sampleId);
                expect(item).toHaveAttribute('data-page-sample-ids', joinIds(firstPage));
            });
            const card = screen.getAllByTestId('mcap-sequence-grid-item')[0];
            expect(card).toHaveStyle({ width: `${items[0].dataset.width}px` });
        });

        it('keeps the page sample ids of the first page when a second page loads', async () => {
            // Tall enough to mount cards of the second page.
            vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(3000);
            const { rerender } = render(McapSequencesGridTestWrapper, {
                props: { ...defaultProps, sequences: firstPage }
            });

            await rerender({ ...defaultProps, sequences: twoPages });

            const items = screen.getAllByTestId('fake-grid-item');
            expect(items[0]).toHaveAttribute('data-page-sample-ids', joinIds(firstPage));
            expect(items[GRID_PAGE_SIZE]).toHaveAttribute(
                'data-page-sample-ids',
                joinIds(twoPages.slice(GRID_PAGE_SIZE))
            );
        });

        it('selects a card on a click and opens it on a double click', async () => {
            const onSequenceSelect = vi.fn();
            const onSequenceOpen = vi.fn();
            render(McapSequencesGridTestWrapper, {
                props: { ...defaultProps, onSequenceSelect, onSequenceOpen }
            });
            const item = screen.getByTestId('fake-grid-item');

            await fireEvent.click(item);
            expect(onSequenceSelect).toHaveBeenCalledExactlyOnceWith('sequence-1', 0, false);

            await fireEvent.dblClick(item);
            expect(onSequenceOpen).toHaveBeenCalledExactlyOnceWith('sequence-1');
        });
    });
});
