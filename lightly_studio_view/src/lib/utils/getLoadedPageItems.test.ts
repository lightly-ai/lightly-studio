import { describe, expect, it } from 'vitest';
import { GRID_PAGE_SIZE } from '#lib/constants.ts';
import { getLoadedPageItems } from './getLoadedPageItems';

const createIds = (count: number) => Array.from({ length: count }, (_, index) => `sample-${index}`);

describe('getLoadedPageItems', () => {
    const firstPage = createIds(GRID_PAGE_SIZE);

    it('gives the same page for each item of the page', () => {
        const items = createIds(GRID_PAGE_SIZE * 2);

        expect(getLoadedPageItems(items, 0)).toEqual(firstPage);
        expect(getLoadedPageItems(items, GRID_PAGE_SIZE - 1)).toEqual(firstPage);
        expect(getLoadedPageItems(items, GRID_PAGE_SIZE)).toEqual(items.slice(GRID_PAGE_SIZE));
    });

    it('does not change a page when more pages load', () => {
        expect(getLoadedPageItems(firstPage, 5)).toEqual(firstPage);
        expect(getLoadedPageItems(createIds(GRID_PAGE_SIZE * 3), 5)).toEqual(firstPage);
    });

    it('gives a short last page', () => {
        const items = createIds(GRID_PAGE_SIZE + 2);

        expect(getLoadedPageItems(items, GRID_PAGE_SIZE + 1)).toEqual(items.slice(GRID_PAGE_SIZE));
    });
});
