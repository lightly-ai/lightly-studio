import { beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import GridTestWrapper from './GridTestWrapper.test.svelte';
import GridWithItemsTestWrapper from './GridWithItemsTestWrapper.test.svelte';

class MockResizeObserver {
    callback: ResizeObserverCallback;

    constructor(callback: ResizeObserverCallback) {
        this.callback = callback;
    }

    observe(target: Element) {
        this.callback(
            [
                {
                    target,
                    contentRect: { width: 800, height: 600 } as DOMRectReadOnly,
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

describe('Grid', () => {
    beforeEach(() => {
        vi.restoreAllMocks();
        global.ResizeObserver = MockResizeObserver as unknown as typeof ResizeObserver;
        Element.prototype.scrollTo = vi.fn();
        vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(600);

        vi.spyOn(window, 'requestAnimationFrame').mockImplementation((callback) => {
            callback(0);
            return 0;
        });
    });

    it('renders viewport container and virtualized items', () => {
        const { container } = render(GridTestWrapper);

        const viewport = container.querySelector('.viewport');
        expect(viewport).toBeInTheDocument();

        const firstItem = container.querySelector('[data-testid="grid-item-0"]');
        expect(firstItem).toBeInTheDocument();
    });

    it('waits for layout before mounting only visible and overscan items', async () => {
        const observers: MockResizeObserver[] = [];
        const observe = vi
            .spyOn(MockResizeObserver.prototype, 'observe')
            .mockImplementation(function (this: MockResizeObserver) {
                observers.push(this);
            });
        const { container } = render(GridTestWrapper, {
            props: { itemCount: 100, columnCount: 6, overScan: 2 }
        });
        expect(container.querySelectorAll('[data-testid^="grid-item-"]')).toHaveLength(0);

        await act(() => {
            observe.mockRestore();
            for (const observer of observers) {
                observer.observe(container);
            }
        });

        await waitFor(() => {
            // 804px width gives 134px cells: five visible rows plus two overscan rows.
            expect(container.querySelectorAll('[data-testid^="grid-item-"]')).toHaveLength(42);
        });
    });

    it('renders the footer snippet', () => {
        const { container } = render(GridTestWrapper);

        const footer = container.querySelector('[data-testid="grid-footer"]');
        expect(footer).toBeInTheDocument();
    });

    it('forwards scroll events through onScroll', () => {
        const onScroll = vi.fn();
        const { container } = render(GridTestWrapper, { props: { onScroll } });

        const grid = container.querySelector('[data-testid="grid"]');
        expect(grid).toBeInTheDocument();

        if (!grid) {
            throw new Error('Expected grid element to be rendered');
        }

        Object.defineProperty(grid, 'scrollTop', {
            writable: true,
            configurable: true,
            value: 120
        });

        grid.dispatchEvent(new Event('scroll'));

        expect(onScroll).toHaveBeenCalledTimes(1);
    });

    it('restores initial scroll position', async () => {
        render(GridTestWrapper, { props: { initialScrollPosition: 420 } });

        await waitFor(() => {
            expect(Element.prototype.scrollTo).toHaveBeenCalledWith(
                expect.objectContaining({ top: 420 })
            );
        });
    });

    it('retries the restore when the height changes after a clamped scroll', async () => {
        const scroll = mockClampedScroll({ scrollHeight: 1000 });
        const { resize } = trackResizeObservers();
        render(GridTestWrapper, { props: { initialScrollPosition: 420 } });

        // 600px height allows a maximum scrollTop of 400.
        await waitFor(() => expect(scroll.top()).toBe(400));

        await act(() => resize(500));

        await waitFor(() => expect(scroll.top()).toBe(420));
    });

    it('stops the restore when the user scrolls', async () => {
        const scroll = mockClampedScroll({ scrollHeight: 1000 });
        const { resize } = trackResizeObservers();
        const { container } = render(GridTestWrapper, { props: { initialScrollPosition: 420 } });
        await waitFor(() => expect(scroll.top()).toBe(400));

        container.querySelector('.viewport')?.dispatchEvent(new Event('wheel'));
        await act(() => resize(500));

        const restoreCalls = vi
            .mocked(Element.prototype.scrollTo)
            .mock.calls.filter(([options]) => (options as ScrollToOptions).top === 420);
        expect(restoreCalls).toHaveLength(1);
        expect(scroll.top()).toBe(400);
    });

    it('resets scroll when scrollResetKey changes', async () => {
        const { rerender } = render(GridTestWrapper, {
            props: { scrollResetKey: 'initial' }
        });

        await rerender({ scrollResetKey: 'changed' });

        await waitFor(() => {
            expect(Element.prototype.scrollTo).toHaveBeenCalledWith(
                expect.objectContaining({ top: 0 })
            );
        });
    });

    describe('keyboard navigation', () => {
        // 804px width and 3 columns give 268px cells: rows 0-2 are visible in 600px.
        const CELL_SIZE = 268;
        const VIEWPORT_HEIGHT = 600;
        const defaultProps = { itemCount: 30, columnCount: 3 };
        const getTile = (index: number) => screen.getByTestId(`grid-item-${index}`);

        it('moves the focus with the arrow keys', async () => {
            render(GridWithItemsTestWrapper, { props: defaultProps });
            getTile(0).focus();

            await fireEvent.keyDown(getTile(0), { key: 'ArrowRight' });
            expect(getTile(1)).toHaveFocus();

            await fireEvent.keyDown(getTile(1), { key: 'ArrowDown' });
            expect(getTile(4)).toHaveFocus();

            await fireEvent.keyDown(getTile(4), { key: 'ArrowLeft' });
            expect(getTile(3)).toHaveFocus();

            await fireEvent.keyDown(getTile(3), { key: 'ArrowUp' });
            expect(getTile(0)).toHaveFocus();
        });

        it('keeps the focused tile as the one Tab stop', async () => {
            render(GridWithItemsTestWrapper, { props: defaultProps });
            expect(getTile(0)).toHaveAttribute('tabindex', '0');
            expect(getTile(1)).toHaveAttribute('tabindex', '-1');

            getTile(0).focus();
            await fireEvent.keyDown(getTile(0), { key: 'ArrowRight' });

            expect(getTile(0)).toHaveAttribute('tabindex', '-1');
            expect(getTile(1)).toHaveAttribute('tabindex', '0');
        });

        it('does not scroll the grid at its edge', async () => {
            render(GridWithItemsTestWrapper, { props: defaultProps });
            getTile(0).focus();
            // The virtual grid sets its scroll position on mount.
            vi.mocked(Element.prototype.scrollTo).mockClear();

            const isNotPrevented = await fireEvent.keyDown(getTile(0), { key: 'ArrowUp' });

            expect(isNotPrevented).toBe(false);
            expect(getTile(0)).toHaveFocus();
            expect(Element.prototype.scrollTo).not.toHaveBeenCalled();
        });

        it('ignores arrow keys with a modifier key', async () => {
            render(GridWithItemsTestWrapper, { props: defaultProps });
            getTile(0).focus();

            const isNotPrevented = await fireEvent.keyDown(getTile(0), {
                key: 'ArrowRight',
                shiftKey: true
            });

            expect(isNotPrevented).toBe(true);
            expect(getTile(0)).toHaveFocus();
        });

        it('scrolls to a tile that is not rendered and focuses it when it renders', async () => {
            render(GridWithItemsTestWrapper, { props: { ...defaultProps, itemCount: 60 } });
            const lastRenderedIndex = getRenderedIndices().at(-1) ?? 0;
            const targetIndex = lastRenderedIndex + 3;
            // The grid scrolls only far enough to show the full row at the bottom.
            const targetTop = (Math.floor(targetIndex / 3) + 1) * CELL_SIZE - VIEWPORT_HEIGHT;
            getTile(lastRenderedIndex).focus();

            await fireEvent.keyDown(getTile(lastRenderedIndex), { key: 'ArrowDown' });

            expect(screen.queryByTestId(`grid-item-${targetIndex}`)).not.toBeInTheDocument();
            expect(Element.prototype.scrollTo).toHaveBeenCalledWith(
                expect.objectContaining({ top: targetTop })
            );

            await scrollGridTo(targetTop);

            await waitFor(() => expect(getTile(targetIndex)).toHaveFocus());
            expect(getTile(targetIndex)).toHaveAttribute('tabindex', '0');
        });

        it('keeps the tile that the user focuses before the requested tile renders', async () => {
            render(GridWithItemsTestWrapper, { props: { ...defaultProps, itemCount: 60 } });
            const lastRenderedIndex = getRenderedIndices().at(-1) ?? 0;
            const targetIndex = lastRenderedIndex + 3;
            getTile(lastRenderedIndex).focus();
            await fireEvent.keyDown(getTile(lastRenderedIndex), { key: 'ArrowDown' });

            // The row of this tile stays rendered after the scroll.
            const userChoiceIndex = lastRenderedIndex - 1;
            getTile(userChoiceIndex).focus();
            await scrollGridTo((Math.floor(targetIndex / 3) + 1) * CELL_SIZE - VIEWPORT_HEIGHT);

            expect(getTile(targetIndex)).toBeInTheDocument();
            expect(getTile(userChoiceIndex)).toHaveFocus();
        });

        it('calls the key handler of the caller, which can cancel the navigation', async () => {
            const onViewportKeyDown = vi.fn((event: KeyboardEvent) => event.preventDefault());
            render(GridWithItemsTestWrapper, {
                props: { ...defaultProps, onViewportKeyDown }
            });
            getTile(0).focus();

            await fireEvent.keyDown(getTile(0), { key: 'ArrowRight' });

            expect(onViewportKeyDown).toHaveBeenCalledOnce();
            expect(getTile(0)).toHaveFocus();
        });

        function getRenderedIndices(): number[] {
            return screen
                .getAllByTestId(/^grid-item-\d+$/)
                .map((tile) => Number(tile.dataset.index))
                .sort((a, b) => a - b);
        }

        async function scrollGridTo(scrollTop: number) {
            const grid = screen.getByTestId('grid');
            Object.defineProperty(grid, 'scrollTop', { configurable: true, value: scrollTop });
            await fireEvent.scroll(grid);
        }
    });
});

function mockClampedScroll({ scrollHeight }: { scrollHeight: number }) {
    let scrollTop = 0;
    vi.spyOn(Element.prototype, 'scrollTop', 'get').mockImplementation(() => scrollTop);
    Element.prototype.scrollTo = vi.fn(function (
        this: Element,
        options?: ScrollToOptions | number
    ) {
        const top = typeof options === 'number' ? 0 : (options?.top ?? 0);
        scrollTop = Math.min(top, scrollHeight - this.clientHeight);
    }) as typeof Element.prototype.scrollTo;
    return { top: () => scrollTop };
}

function trackResizeObservers() {
    const observed: Array<[MockResizeObserver, Element]> = [];
    const observe = MockResizeObserver.prototype.observe;
    vi.spyOn(MockResizeObserver.prototype, 'observe').mockImplementation(function (
        this: MockResizeObserver,
        target: Element
    ) {
        observed.push([this, target]);
        observe.call(this, target);
    });

    const resize = (clientHeight: number) => {
        vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(clientHeight);
        for (const [observer, target] of observed) {
            observe.call(observer, target);
        }
    };
    return { resize };
}
