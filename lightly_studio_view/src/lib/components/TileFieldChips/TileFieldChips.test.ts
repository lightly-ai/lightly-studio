import { render, screen, within } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { TileChip } from './getTileChips';
import TileFieldChipsTestWrapper from './TileFieldChipsTestWrapper.test.svelte';

const CHIP_WIDTH = 60;
const MORE_CHIP_WIDTH = 30;
const NARROW_ROW_WIDTH = 100;

const chips: TileChip[] = [
    { id: 'tag:t1', kind: 'tag', text: 'checked', group: 'Tags' },
    { id: 'tag:t2', kind: 'tag', text: 'fixed', group: 'Tags' },
    { id: 'tag:t3', kind: 'tag', text: 'indoor', group: 'Tags' },
    { id: 'tag:t4', kind: 'tag', text: 'outdoor', group: 'Tags' },
    {
        id: 'metadata:camera',
        kind: 'metadata',
        label: 'camera',
        text: 'cam_03',
        group: 'camera'
    }
];

// jsdom has no layout. The row reports NARROW_ROW_WIDTH, the +N chip MORE_CHIP_WIDTH, and every
// other measured element CHIP_WIDTH.
const renderTile = () => {
    const onSelect = vi.fn();
    render(TileFieldChipsTestWrapper, { props: { chips, onSelect } });
    return { onSelect, row: screen.getByTestId('tile-field-chips') };
};

describe('TileFieldChips', () => {
    beforeEach(() => {
        vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(function (
            this: HTMLElement
        ) {
            return this.dataset.testid === 'tile-field-chips' ? NARROW_ROW_WIDTH : 0;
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

    it('folds the chips that do not fit in two rows into +N, which lists them on hover', async () => {
        const { row } = renderTile();

        expect(within(row).getByText('fixed')).toBeInTheDocument();
        expect(within(row).queryByText('indoor')).not.toBeInTheDocument();

        await userEvent.hover(within(row).getByText('+3'));
        const tooltip = await screen.findByRole('tooltip');
        expect(tooltip).toHaveTextContent(/^Tags\s*indoor, outdoor\s*camera\s*cam_03$/);
    });

    it('lists the hidden chips when +N gets the keyboard focus', async () => {
        const { row } = renderTile();

        const moreChip = within(row).getByText('+3').closest<HTMLElement>('[tabindex="0"]');
        moreChip?.focus();

        const tooltip = await screen.findByRole('tooltip');
        expect(within(tooltip).getByText('indoor, outdoor')).toBeInTheDocument();
    });

    it('lets a click on +N select the tile', async () => {
        const { onSelect, row } = renderTile();

        await userEvent.click(within(row).getByText('+3'));

        expect(onSelect).toHaveBeenCalledTimes(1);
    });
});
