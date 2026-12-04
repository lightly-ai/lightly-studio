import { setGridFocusContext } from './gridFocusContext';
import {
    getArrowKeyTargetIndex,
    getRevealScrollTop,
    getTabStopIndex,
    getVisibleIndexRange,
    isArrowKey
} from './gridKeyboardNavigation';

interface GridLayout {
    itemCount: number;
    columnCount: number;
    cellSize: number;
    viewportHeight: number;
}

interface UseGridKeyboardNavigationParams {
    getLayout: () => GridLayout;
    getScrollTop: () => number;
    scrollToPosition: (scrollTop: number) => void;
}

/**
 * Moves the keyboard focus between the tiles of a virtual grid with the arrow keys and keeps
 * one tile as the Tab stop of the grid. A tile takes part if it has a `data-index` attribute
 * and reads the focus context, as `GridItem` does. Call it during component initialization.
 */
export function useGridKeyboardNavigation({
    getLayout,
    getScrollTop,
    scrollToPosition
}: UseGridKeyboardNavigationParams) {
    let activeIndex = $state(0);
    let scrollTop = $state(0);
    let focusRequestIndex = $state<number | undefined>(undefined);

    const tabStopIndex = $derived(
        getTabStopIndex({
            activeIndex,
            visibleRange: getVisibleIndexRange({ ...getLayout(), scrollTop })
        })
    );

    setGridFocusContext({
        isTabStop: (index) => index === tabStopIndex,
        isFocusRequested: (index) => index === focusRequestIndex,
        clearFocusRequest: () => {
            focusRequestIndex = undefined;
        }
    });

    function handleKeyDown(event: KeyboardEvent) {
        const index = getTileIndex(event.target);
        if (index === undefined || !isArrowKey(event.key) || hasModifierKey(event)) {
            return;
        }
        // The arrow keys must not scroll the grid, also at its edges.
        event.preventDefault();

        const { columnCount, itemCount } = getLayout();
        const targetIndex = getArrowKeyTargetIndex({
            key: event.key,
            index,
            columnCount,
            itemCount
        });
        if (targetIndex !== undefined) {
            focusTile(targetIndex);
        }
    }

    function handleFocusIn(event: FocusEvent) {
        const index = getTileIndex(event.target);
        if (index !== undefined) {
            activeIndex = index;
            // A tile that the user focuses cancels the request for a tile that is not rendered.
            focusRequestIndex = undefined;
        }
    }

    function trackScrollTop(nextScrollTop: number) {
        scrollTop = nextScrollTop;
    }

    function focusTile(index: number) {
        activeIndex = index;
        // The tile focuses itself when it renders, without a scroll: the browser centers a
        // focused element that is out of view, so the grid scrolls by the smallest distance.
        focusRequestIndex = index;
        const currentScrollTop = getScrollTop();
        const revealScrollTop = getRevealScrollTop({
            ...getLayout(),
            index,
            scrollTop: currentScrollTop
        });
        if (revealScrollTop !== currentScrollTop) {
            scrollToPosition(revealScrollTop);
        }
    }

    return { handleKeyDown, handleFocusIn, trackScrollTop };
}

function getTileIndex(target: EventTarget | null): number | undefined {
    if (!(target instanceof HTMLElement) || target.dataset.index === undefined) {
        return undefined;
    }
    return Number(target.dataset.index);
}

function hasModifierKey(event: KeyboardEvent): boolean {
    return event.altKey || event.ctrlKey || event.metaKey || event.shiftKey;
}
