import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/svelte';
import { get } from 'svelte/store';
import '@testing-library/jest-dom';
import userEvent from '@testing-library/user-event';
import { useTileFields } from '$lib/hooks';
import {
    getImageTileFieldGroups,
    MCAP_TILE_FIELD_GRID,
    type TileFieldGrid
} from './tileFieldGroups';
import TileFieldsMenu from './TileFieldsMenu.svelte';

// No default fields, so each test starts from an empty choice.
const imageGrid: TileFieldGrid = {
    groups: getImageTileFieldGroups({
        tags: [{ tag_id: 't1', name: 'train' }],
        collectionIdToName: { s1: 'model_v1' },
        metadataKeys: ['camera', 'location']
    }),
    defaultFieldIds: []
};

const renderMenu = (collectionId: string, compact = false, grid = imageGrid) =>
    render(TileFieldsMenu, { props: { collectionId, grid, compact } });

const storeFields = (collectionId: string, fieldIds: string[]) =>
    useTileFields().tileFields.update((all) => ({ ...all, [collectionId]: fieldIds }));

const openAndClear = async () => {
    await fireEvent.click(screen.getByTestId('tile-fields-trigger'));
    await fireEvent.click(screen.getByRole('button', { name: 'Clear' }));
};

describe('TileFieldsMenu', () => {
    it('shows no count on the trigger before the user picks fields', () => {
        renderMenu('c-default');

        const trigger = screen.getByTestId('tile-fields-trigger');
        expect(trigger).toHaveTextContent('Show on thumbnails');
        expect(screen.queryByTestId('tile-fields-count')).not.toBeInTheDocument();
        expect(trigger).toHaveAttribute('aria-label', 'Show on thumbnails');
    });

    it('counts a ticked row on the trigger', async () => {
        renderMenu('c-tick');

        await fireEvent.click(screen.getByTestId('tile-fields-trigger'));
        await fireEvent.click(screen.getByText('location'));

        expect(get(useTileFields().tileFields)['c-tick']).toEqual(['metadata:location']);
        expect(screen.getByTestId('tile-fields-count')).toHaveTextContent('1');
        expect(screen.getByTestId('tile-fields-trigger')).toHaveAttribute(
            'aria-label',
            'Show on thumbnails, 1 field shown'
        );
    });

    it('toggles the row picked with the arrow keys and Enter', async () => {
        renderMenu('c-keys');

        await fireEvent.click(screen.getByTestId('tile-fields-trigger'));
        const search = screen.getByLabelText('Search fields');
        // Matches "Classifications", "camera" and "location", in this order.
        await fireEvent.input(search, { target: { value: 'ca' } });
        await fireEvent.keyDown(search, { key: 'ArrowDown' });
        await fireEvent.keyDown(search, { key: 'Enter' });

        expect(screen.getByText('camera').closest('[aria-checked]')).toHaveAttribute(
            'aria-checked',
            'true'
        );
    });

    it('does not count a stored field that no longer has a row', () => {
        storeFields('c-stale', ['tag:gone', 'classifications']);

        renderMenu('c-stale');

        expect(screen.getByTestId('tile-fields-count')).toHaveTextContent('1');
    });

    it('filters the rows by the search', async () => {
        renderMenu('c-search');

        await fireEvent.click(screen.getByTestId('tile-fields-trigger'));
        await fireEvent.input(screen.getByLabelText('Search fields'), {
            target: { value: 'cam' }
        });

        expect(screen.getByText('camera')).toBeInTheDocument();
        expect(screen.queryByText('location')).not.toBeInTheDocument();
        expect(screen.queryByText('train')).not.toBeInTheDocument();

        await fireEvent.input(screen.getByLabelText('Search fields'), {
            target: { value: 'zebra' }
        });
        expect(screen.getByText('No matching fields')).toBeInTheDocument();
    });

    it('lists the shown fields first, with a count and a Clear link', async () => {
        storeFields('c-showing', ['metadata:camera', 'tag:t1']);
        renderMenu('c-showing');

        await fireEvent.click(screen.getByTestId('tile-fields-trigger'));

        const showing = screen.getByTestId('tile-fields-showing');
        expect(within(showing).getByText('Showing on thumbnails (2)')).toBeInTheDocument();
        expect(within(showing).getByText('camera')).toBeInTheDocument();
        expect(within(showing).getByText('train')).toBeInTheDocument();
        expect(
            showing.compareDocumentPosition(screen.getByText('Tags')) &
                Node.DOCUMENT_POSITION_FOLLOWING
        ).toBeTruthy();
    });

    it("shows the grid's default fields until the user picks some", async () => {
        renderMenu('c-grid-default', false, { ...imageGrid, defaultFieldIds: ['classifications'] });

        await fireEvent.click(screen.getByTestId('tile-fields-trigger'));

        expect(screen.getByTestId('tile-fields-count')).toHaveTextContent('1');
        expect(screen.getByText('Showing on thumbnails (1)')).toBeInTheDocument();
    });

    it('hides the shown fields during a search, so each match shows once', async () => {
        storeFields('c-showing-search', ['metadata:camera', 'tag:t1']);
        renderMenu('c-showing-search');

        await fireEvent.click(screen.getByTestId('tile-fields-trigger'));
        const search = screen.getByLabelText('Search fields');
        await fireEvent.input(search, { target: { value: 'cam' } });

        expect(screen.queryByTestId('tile-fields-showing')).not.toBeInTheDocument();
        expect(screen.getAllByText('camera')).toHaveLength(1);

        await fireEvent.input(search, { target: { value: '' } });
        expect(screen.getByText('Showing on thumbnails (2)')).toBeInTheDocument();
    });

    it('does not add a row ticked while open to the Showing group until the next open', async () => {
        renderMenu('c-snapshot');

        await fireEvent.click(screen.getByTestId('tile-fields-trigger'));
        await fireEvent.click(screen.getByText('location'));
        expect(screen.queryByTestId('tile-fields-showing')).not.toBeInTheDocument();

        await fireEvent.keyDown(document.body, { key: 'Escape' });
        await fireEvent.click(screen.getByTestId('tile-fields-trigger'));

        expect(screen.getByText('Showing on thumbnails (1)')).toBeInTheDocument();
    });

    it('clears the fields of the collection with Clear and drops the count', async () => {
        storeFields('c-clear', ['tag:t1']);
        renderMenu('c-clear');
        expect(screen.getByTestId('tile-fields-count')).toHaveTextContent('1');

        await openAndClear();

        expect(get(useTileFields().tileFields)['c-clear']).toEqual([]);
        expect(screen.queryByTestId('tile-fields-showing')).not.toBeInTheDocument();
        expect(screen.getByLabelText('Search fields')).toHaveFocus();
        expect(screen.queryByTestId('tile-fields-count')).not.toBeInTheDocument();
        expect(screen.getByTestId('tile-fields-trigger')).toHaveAttribute(
            'aria-label',
            'Show on thumbnails'
        );
    });

    it('clears the fields with Enter on a focused Clear, not the highlighted row', async () => {
        storeFields('c-clear-enter', ['tag:t1', 'metadata:camera']);
        renderMenu('c-clear-enter');

        await fireEvent.click(screen.getByTestId('tile-fields-trigger'));
        screen.getByRole('button', { name: 'Clear' }).focus();
        await userEvent.keyboard('{Enter}');

        expect(screen.queryByTestId('tile-fields-showing')).not.toBeInTheDocument();
        expect(screen.queryByTestId('tile-fields-count')).not.toBeInTheDocument();
    });

    it('counts the stored filename and drops the count after Clear', async () => {
        storeFields('c-mcap', ['filename']);
        renderMenu('c-mcap', false, MCAP_TILE_FIELD_GRID);
        expect(screen.getByTestId('tile-fields-count')).toHaveTextContent('1');

        await openAndClear();

        expect(screen.queryByTestId('tile-fields-count')).not.toBeInTheDocument();
    });

    it('hides the text but keeps the aria-label when compact', () => {
        storeFields('c-compact', ['tag:t1']);
        renderMenu('c-compact', true);

        const trigger = screen.getByTestId('tile-fields-trigger');
        expect(trigger).not.toHaveTextContent('Show on thumbnails');
        expect(trigger).toHaveAttribute('aria-label', 'Show on thumbnails, 1 field shown');
    });
});
