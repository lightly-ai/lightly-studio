import { render, screen, within } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { tick } from 'svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { TileChip } from './getTileChips';
import TileFieldChipsTestWrapper from './TileFieldChipsTestWrapper.test.svelte';

const CHIP_WIDTH = 60;
const MORE_CHIP_WIDTH = 30;
const NARROW_ROW_WIDTH = 100;
const WIDE_ROW_WIDTH = 1000;

const chips: TileChip[] = [
    { id: 'tag:t1', kind: 'tag', text: 'checked', title: 'Tag: checked' },
    { id: 'tag:t2', kind: 'tag', text: 'fixed', title: 'Tag: fixed' },
    {
        id: 'metadata:camera',
        kind: 'metadata',
        label: 'camera',
        text: 'cam_03',
        title: 'camera: cam_03'
    }
];

// jsdom has no layout. The row reports `rowWidth`, the +N chip MORE_CHIP_WIDTH, and every other
// measured element CHIP_WIDTH. The ResizeObserver mock reports a resize on demand.
let rowWidth = NARROW_ROW_WIDTH;
const observedElements = new Set<Element>();
let resizeCallback: ResizeObserverCallback | undefined;

class ResizeObserverMock {
    constructor(callback: ResizeObserverCallback) {
        resizeCallback = callback;
    }
    observe(target: Element) {
        observedElements.add(target);
    }
    unobserve(target: Element) {
        observedElements.delete(target);
    }
    disconnect() {}
}
vi.stubGlobal('ResizeObserver', ResizeObserverMock);

const reportResize = async () => {
    const entries = [...observedElements].map((target) => ({ target }));
    resizeCallback?.(entries as ResizeObserverEntry[], {} as ResizeObserver);
    await tick();
};

const renderTile = () => {
    const onSelect = vi.fn();
    render(TileFieldChipsTestWrapper, { props: { chips, onSelect } });
    return { onSelect, row: screen.getByTestId('tile-field-chips') };
};

describe('TileFieldChips', () => {
    beforeEach(() => {
        rowWidth = NARROW_ROW_WIDTH;
        vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(function (
            this: HTMLElement
        ) {
            return this.dataset.testid === 'tile-field-chips' ? rowWidth : 0;
        });
        vi.spyOn(HTMLElement.prototype, 'offsetWidth', 'get').mockImplementation(function (
            this: HTMLElement
        ) {
            return this.textContent?.trim().startsWith('+') ? MORE_CHIP_WIDTH : CHIP_WIDTH;
        });
    });

    afterEach(() => {
        vi.restoreAllMocks();
    });

    it('folds the chips that do not fit into +N, which lists them on hover', async () => {
        const { row } = renderTile();

        expect(within(row).getAllByTestId('tile-field-chip')).toHaveLength(1);
        expect(within(row).getByText('checked')).toBeInTheDocument();

        await userEvent.hover(within(row).getByText('+2'));
        const tooltip = await screen.findByRole('tooltip');
        expect(tooltip).toHaveTextContent('Tag: fixed');
        expect(tooltip).toHaveTextContent('camera: cam_03');
    });

    it('lets a click on +N select the tile', async () => {
        const { onSelect, row } = renderTile();

        await userEvent.click(within(row).getByText('+2'));

        expect(onSelect).toHaveBeenCalledTimes(1);
    });

    it('measures again when the row resizes', async () => {
        rowWidth = WIDE_ROW_WIDTH;
        const { row } = renderTile();
        expect(within(row).getAllByTestId('tile-field-chip')).toHaveLength(3);
        expect(within(row).queryByText('+2')).not.toBeInTheDocument();

        rowWidth = NARROW_ROW_WIDTH;
        await reportResize();

        expect(within(row).getAllByTestId('tile-field-chip')).toHaveLength(1);
        expect(within(row).getByText('+2')).toBeInTheDocument();
    });
});
