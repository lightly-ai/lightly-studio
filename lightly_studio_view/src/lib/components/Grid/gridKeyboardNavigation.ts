export type ArrowKey = 'ArrowLeft' | 'ArrowRight' | 'ArrowUp' | 'ArrowDown';

const ARROW_KEYS: ReadonlySet<string> = new Set<ArrowKey>([
    'ArrowLeft',
    'ArrowRight',
    'ArrowUp',
    'ArrowDown'
]);

export interface IndexRange {
    firstIndex: number;
    lastIndex: number;
}

/** Size of a grid and of its viewport, in pixels where it is a length. */
export interface GridLayout {
    itemCount: number;
    columnCount: number;
    cellSize: number;
    viewportHeight: number;
}

interface ArrowKeyTargetIndexParams extends Pick<GridLayout, 'columnCount' | 'itemCount'> {
    key: ArrowKey;
    index: number;
}

interface VisibleIndexRangeParams extends GridLayout {
    scrollTop: number;
}

interface RevealScrollTopParams extends Pick<
    GridLayout,
    'cellSize' | 'columnCount' | 'viewportHeight'
> {
    index: number;
    scrollTop: number;
}

interface TabStopIndexParams {
    activeIndex: number;
    visibleRange: IndexRange | undefined;
}

export function isArrowKey(key: string): key is ArrowKey {
    return ARROW_KEYS.has(key);
}

/**
 * Returns the index of the tile that an arrow key moves the focus to, or undefined at the
 * edge of the grid. Left and Right move by one tile, Up and Down move by one row. Down from
 * a column that the partial last row does not have moves to the last tile.
 */
export function getArrowKeyTargetIndex({
    key,
    index,
    columnCount,
    itemCount
}: ArrowKeyTargetIndexParams): number | undefined {
    const lastIndex = itemCount - 1;
    const targetIndex = index + getIndexStep(key, columnCount);
    if (targetIndex >= 0 && targetIndex <= lastIndex) {
        return targetIndex;
    }

    const isAboveLastRow = getRow(index, columnCount) < getRow(lastIndex, columnCount);
    if (key === 'ArrowDown' && isAboveLastRow) {
        return lastIndex;
    }
    return undefined;
}

/**
 * Returns the indices of the first and the last tile that the viewport shows, also the
 * partially visible ones. Returns undefined before the grid has a layout.
 */
export function getVisibleIndexRange({
    scrollTop,
    viewportHeight,
    cellSize,
    columnCount,
    itemCount
}: VisibleIndexRangeParams): IndexRange | undefined {
    if (cellSize <= 0 || itemCount <= 0) {
        return undefined;
    }

    const lastIndex = itemCount - 1;
    const firstRow = Math.floor(scrollTop / cellSize);
    // A row that starts exactly at the bottom edge is not visible.
    const lastRow = Math.ceil((scrollTop + viewportHeight) / cellSize) - 1;
    return {
        firstIndex: Math.min(firstRow * columnCount, lastIndex),
        lastIndex: Math.min((lastRow + 1) * columnCount - 1, lastIndex)
    };
}

/**
 * Returns the smallest scroll position that shows the full row of the tile, as the browser
 * does when it scrolls a focused element into view.
 */
export function getRevealScrollTop({
    index,
    scrollTop,
    viewportHeight,
    cellSize,
    columnCount
}: RevealScrollTopParams): number {
    const rowTop = getRow(index, columnCount) * cellSize;
    const rowBottom = rowTop + cellSize;
    if (rowTop < scrollTop) {
        return rowTop;
    }
    if (rowBottom > scrollTop + viewportHeight) {
        return rowBottom - viewportHeight;
    }
    return scrollTop;
}

/**
 * Returns the index of the tile that is the one Tab stop of the grid: the last focused tile
 * if the viewport shows it, else the first visible tile. The virtual grid removes tiles that
 * are out of view, so a Tab stop out of view removes the grid from the Tab order.
 */
export function getTabStopIndex({ activeIndex, visibleRange }: TabStopIndexParams): number {
    if (!visibleRange) {
        return activeIndex;
    }
    const isActiveVisible =
        activeIndex >= visibleRange.firstIndex && activeIndex <= visibleRange.lastIndex;
    return isActiveVisible ? activeIndex : visibleRange.firstIndex;
}

function getIndexStep(key: ArrowKey, columnCount: number): number {
    switch (key) {
        case 'ArrowLeft':
            return -1;
        case 'ArrowRight':
            return 1;
        case 'ArrowUp':
            return -columnCount;
        case 'ArrowDown':
            return columnCount;
    }
}

function getRow(index: number, columnCount: number): number {
    return Math.floor(index / columnCount);
}
