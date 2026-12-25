import { GRID_PAGE_SIZE } from '#lib/constants.ts';

/**
 * Returns the grid items that were loaded in the same page as the item at `index`.
 *
 * A grid loads its items in pages of `GRID_PAGE_SIZE` and keeps them in one flat list. Only the
 * last page can be short, so the result for an item stays the same when more pages load.
 *
 * @param items All items that the grid has loaded, in grid order.
 * @param index The position of one item in `items`.
 *
 * @example
 * // With a page size of 32, sample 40 is in the second page.
 * getLoadedPageItems(samples, 40); // samples 32 to 63
 */
export const getLoadedPageItems = <T>(items: T[], index: number): T[] => {
    const pageStart = index - (index % GRID_PAGE_SIZE);
    return items.slice(pageStart, pageStart + GRID_PAGE_SIZE);
};
