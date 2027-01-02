<script lang="ts">
    import VirtualGrid from 'svelte-virtual/grid';
    import { untrack, type ComponentProps, type Snippet } from 'svelte';
    import type { HTMLAttributes } from 'svelte/elements';
    import { cn } from '#lib/utils/index.ts';
    import { useGridKeyboardNavigation } from './useGridKeyboardNavigation.svelte';

    const GRID_SCROLL_CLASS = 'grid-scroll';
    const GRID_GAP = 16;
    // Compensates for the scrollbar width so the right edge aligns with the
    // card's p-4 outer padding on the left side.
    const SCROLLBAR_WIDTH_COMPENSATION = 4;
    // User input that ends a pending scroll restore.
    const USER_SCROLL_EVENTS = ['wheel', 'touchstart', 'pointerdown', 'keydown'] as const;

    let viewport: HTMLElement | null = null;
    let clientWidth = $state(0);
    let clientHeight = $state(0);
    let grid: ReturnType<typeof VirtualGrid> | undefined = $state();

    let {
        columnCount,
        itemCount,
        gridItem,
        footerItem,
        overScan,
        overscan,
        onScroll,
        initialScrollPosition,
        scrollResetKey,
        viewportProps,
        gridProps
    }: {
        /** Number of columns in the grid */
        columnCount: number;
        /** Total number of items to display */
        itemCount: number;
        /** Snippet to render each grid item */
        gridItem: Snippet<[{ index: number; style: string; width: number; height: number }]>;
        /** Optional snippet to render footer content */
        footerItem?: Snippet;
        /** Number of rows to render outside the visible area */
        overScan?: number;
        /** Alias for overScan */
        overscan?: number;
        /** Scroll event callback */
        onScroll?: (event: Event) => void;
        /** Initial vertical scroll position */
        initialScrollPosition?: number;
        /** Resets scroll position to top when this key changes */
        scrollResetKey?: string;
        /** Additional HTML attributes for the viewport div */
        viewportProps?: HTMLAttributes<HTMLDivElement>;
        /** Additional props to pass to the VirtualGrid component */
        gridProps?: Partial<ComponentProps<typeof VirtualGrid>>;
    } = $props();

    let previousScrollResetKey = $state(untrack(() => scrollResetKey));
    let previousInitialScrollPosition = $state<number | undefined>(undefined);
    let pendingRestoreRaf: number | undefined;

    const safeColumnCount = $derived(Math.max(1, columnCount));

    const viewportClassName = $derived(cn('viewport h-full w-full', viewportProps?.class));

    const gridClassName = $derived(cn(GRID_SCROLL_CLASS, gridProps?.class));

    const resolvedOverScan = $derived(overScan ?? overscan ?? gridProps?.overScan);

    const resolvedOnScroll = $derived(onScroll ?? gridProps?.onscroll);

    const keyboardNavigation = useGridKeyboardNavigation({
        getLayout: () => ({
            itemCount,
            columnCount: safeColumnCount,
            cellSize,
            viewportHeight: clientHeight
        }),
        getScrollTop,
        scrollToPosition: (scrollTop) => grid?.scrollToPosition(scrollTop)
    });

    $effect(() => {
        if (!viewport) {
            return;
        }

        // Observe the actual scroll container rather than the outer viewport div so
        // that contentRect.width already excludes the scrollbar width when one is
        // visible. Without this, items would be sized for the full viewport width and
        // the last column would partially slide under the scrollbar.
        const scrollView =
            (grid && (viewport.querySelector(`.${GRID_SCROLL_CLASS}`) as HTMLElement | null)) ??
            viewport;

        const resizeObserver = new ResizeObserver((entries) => {
            for (const entry of entries) {
                clientWidth = Math.max(entry.contentRect.width + SCROLLBAR_WIDTH_COMPENSATION, 200);
            }
        });

        resizeObserver.observe(scrollView);

        return () => resizeObserver.disconnect();
    });

    const cellSize = $derived.by(() => {
        if (clientWidth === 0) {
            return 0;
        }

        return Math.max(1, Math.floor(clientWidth / safeColumnCount));
    });

    const itemSize = $derived(Math.max(1, cellSize - GRID_GAP));

    $effect(() => {
        if (scrollResetKey === previousScrollResetKey) {
            return;
        }

        previousScrollResetKey = scrollResetKey;
        // Mark the current initialScrollPosition as already applied so the
        // restore effect does not immediately scroll back after the reset.
        previousInitialScrollPosition = initialScrollPosition ?? undefined;
        cancelPendingRestore();
        grid?.scrollToPosition(0);
    });

    $effect(() => {
        if (cellSize <= 0 || clientHeight <= 0) {
            previousInitialScrollPosition = undefined;
            return;
        }

        if (!grid || initialScrollPosition === undefined || initialScrollPosition === null) {
            return;
        }

        if (previousInitialScrollPosition === initialScrollPosition) {
            return;
        }

        // The first measured height can be stale, so the browser can clamp the
        // scroll position. Keep the restore pending until the target is reached;
        // the effect retries on the next size change.
        const target = initialScrollPosition;
        cancelPendingRestore();
        pendingRestoreRaf = requestAnimationFrame(() => {
            pendingRestoreRaf = undefined;
            grid?.scrollToPosition(target);
            if (Math.abs(getScrollTop() - target) <= 1) {
                previousInitialScrollPosition = target;
            }
        });
    });

    $effect(() => {
        if (!viewport) {
            return;
        }

        const target = viewport;
        for (const eventName of USER_SCROLL_EVENTS) {
            target.addEventListener(eventName, stopRestore, { passive: true });
        }

        return () => {
            for (const eventName of USER_SCROLL_EVENTS) {
                target.removeEventListener(eventName, stopRestore);
            }
        };
    });

    function stopRestore() {
        previousInitialScrollPosition = initialScrollPosition;
        cancelPendingRestore();
    }

    function cancelPendingRestore() {
        if (pendingRestoreRaf !== undefined) {
            cancelAnimationFrame(pendingRestoreRaf);
            pendingRestoreRaf = undefined;
        }
    }

    function handleScroll(event: UIEvent & { currentTarget: EventTarget & HTMLDivElement }) {
        keyboardNavigation.trackScrollTop(event.currentTarget.scrollTop);
        resolvedOnScroll?.(event);
    }

    // Call the handlers of the caller first. A caller can cancel the arrow-key navigation.
    function handleViewportKeyDown(
        event: KeyboardEvent & { currentTarget: EventTarget & HTMLDivElement }
    ) {
        viewportProps?.onkeydown?.(event);
        if (!event.defaultPrevented) {
            keyboardNavigation.handleKeyDown(event);
        }
    }

    function handleViewportFocusIn(
        event: FocusEvent & { currentTarget: EventTarget & HTMLDivElement }
    ) {
        viewportProps?.onfocusin?.(event);
        keyboardNavigation.handleFocusIn(event);
    }

    function getScrollTop(): number {
        return viewport?.querySelector(`.${GRID_SCROLL_CLASS}`)?.scrollTop ?? 0;
    }
</script>

<div
    bind:this={viewport}
    bind:clientHeight
    {...viewportProps}
    class={viewportClassName}
    onkeydown={handleViewportKeyDown}
    onfocusin={handleViewportFocusIn}
>
    <!-- Zero-sized cells can make the virtual grid mount every item and request all thumbnails. -->
    {#if cellSize > 0 && clientHeight > 0}
        <VirtualGrid
            bind:this={grid}
            {...gridProps}
            class={gridClassName}
            itemHeight={cellSize}
            itemWidth={cellSize}
            height={clientHeight}
            {itemCount}
            columnCount={safeColumnCount}
            overScan={resolvedOverScan}
            onscroll={handleScroll}
        >
            {#snippet item({ index, style })}
                {@render gridItem({
                    index,
                    style,
                    width: itemSize,
                    height: itemSize
                })}
            {/snippet}

            {#snippet footer()}
                {@render footerItem?.()}
            {/snippet}
        </VirtualGrid>
    {/if}
</div>

<style>
    .viewport {
        overflow-y: hidden;
    }

    /* Selector must match GRID_SCROLL_CLASS in <script> */
    .viewport :global(.grid-scroll) {
        overflow-x: hidden !important;
    }
</style>
