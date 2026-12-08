import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import { get } from 'svelte/store';
import '@testing-library/jest-dom';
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

const openMenu = () => fireEvent.click(screen.getByTestId('tile-fields-trigger'));

const rowOf = (label: string) => screen.getByText(label).closest('[aria-checked]');

describe('TileFieldsMenu', () => {
    it('labels the trigger "Show", without a count, while the grid shows its default', async () => {
        renderMenu('c-default', false, { ...imageGrid, defaultFieldIds: ['classifications'] });

        const trigger = screen.getByTestId('tile-fields-trigger');
        expect(trigger).toHaveTextContent('Show');
        expect(screen.queryByTestId('tile-fields-count')).not.toBeInTheDocument();
        expect(trigger).toHaveAttribute('aria-label', 'Show on thumbnails');

        await openMenu();
        expect(screen.getByText('Show on thumbnails')).toBeInTheDocument();
        expect(screen.queryByRole('button', { name: 'Reset' })).not.toBeInTheDocument();
    });

    it('counts the shown fields on the trigger after a tick', async () => {
        renderMenu('c-tick');

        await openMenu();
        await fireEvent.click(screen.getByText('location'));

        expect(get(useTileFields().tileFields)['c-tick']).toEqual(['metadata:location']);
        expect(screen.getByTestId('tile-fields-count')).toHaveTextContent('1');
        expect(screen.getByTestId('tile-fields-trigger')).toHaveAttribute(
            'aria-label',
            'Show on thumbnails, 1 field shown'
        );
    });

    it('shows no count for the default fields stored in another order', () => {
        storeFields('c-order', ['tags', 'classifications']);

        renderMenu('c-order', false, {
            ...imageGrid,
            defaultFieldIds: ['classifications', 'tags']
        });

        expect(screen.queryByTestId('tile-fields-count')).not.toBeInTheDocument();
    });

    it('counts zero fields when the user unticks the default fields', async () => {
        renderMenu('c-none', false, { ...imageGrid, defaultFieldIds: ['classifications'] });

        await openMenu();
        await fireEvent.click(screen.getByText('Classifications'));

        expect(screen.getByTestId('tile-fields-count')).toHaveTextContent('0');
    });

    it('toggles the row picked with the arrow keys and Enter', async () => {
        renderMenu('c-keys');

        await openMenu();
        const search = screen.getByLabelText('Search fields');
        // Matches "Classifications", "camera" and "location", in this order.
        await fireEvent.input(search, { target: { value: 'ca' } });
        await fireEvent.keyDown(search, { key: 'ArrowDown' });
        await fireEvent.keyDown(search, { key: 'Enter' });

        expect(rowOf('camera')).toHaveAttribute('aria-checked', 'true');
    });

    it('does not count a stored field that no longer has a row', () => {
        storeFields('c-stale', ['tag:gone', 'classifications']);

        renderMenu('c-stale');

        expect(screen.getByTestId('tile-fields-count')).toHaveTextContent('1');
    });

    it('filters the rows by the search', async () => {
        renderMenu('c-search');

        await openMenu();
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

    it('offers no search on a grid with fewer than 8 options', async () => {
        renderMenu('c-short', false, MCAP_TILE_FIELD_GRID);

        await openMenu();

        expect(screen.getByText('Filename')).toBeInTheDocument();
        expect(screen.queryByLabelText('Search fields')).not.toBeInTheDocument();
    });

    it('toggles the highlighted row with Enter on a grid without search', async () => {
        renderMenu('c-short-keys', false, MCAP_TILE_FIELD_GRID);

        await openMenu();
        await fireEvent.keyDown(document.activeElement ?? document.body, { key: 'Enter' });

        expect(rowOf('Filename')).toHaveAttribute('aria-checked', 'true');
    });

    it('lists each shown field once, ticked in its own group', async () => {
        storeFields('c-ticked', ['metadata:camera', 'tag:t1']);
        renderMenu('c-ticked');

        await openMenu();

        expect(screen.getAllByText('camera')).toHaveLength(1);
        expect(rowOf('camera')).toHaveAttribute('aria-checked', 'true');
        expect(rowOf('train')).toHaveAttribute('aria-checked', 'true');
        expect(rowOf('location')).toHaveAttribute('aria-checked', 'false');
        expect(
            screen.getByText('Tags').compareDocumentPosition(screen.getByText('train')) &
                Node.DOCUMENT_POSITION_FOLLOWING
        ).toBeTruthy();
    });

    it('sets the grid back to its default fields with Reset', async () => {
        storeFields('c-reset', ['tag:t1']);
        renderMenu('c-reset', false, { ...imageGrid, defaultFieldIds: ['classifications'] });
        expect(screen.getByTestId('tile-fields-count')).toHaveTextContent('1');

        await openMenu();
        await fireEvent.click(screen.getByRole('button', { name: 'Reset' }));

        expect(get(useTileFields().tileFields)['c-reset']).toBeUndefined();
        expect(rowOf('Classifications')).toHaveAttribute('aria-checked', 'true');
        expect(rowOf('train')).toHaveAttribute('aria-checked', 'false');
        expect(screen.queryByRole('button', { name: 'Reset' })).not.toBeInTheDocument();
        expect(screen.getByLabelText('Search fields')).toHaveFocus();
        expect(screen.queryByTestId('tile-fields-count')).not.toBeInTheDocument();
        expect(screen.getByTestId('tile-fields-trigger')).toHaveAttribute(
            'aria-label',
            'Show on thumbnails'
        );
    });

    it('resets the stored filename of a grid without default fields', async () => {
        storeFields('c-mcap', ['filename']);
        renderMenu('c-mcap', false, MCAP_TILE_FIELD_GRID);
        expect(screen.getByTestId('tile-fields-count')).toHaveTextContent('1');

        await openMenu();
        await fireEvent.click(screen.getByRole('button', { name: 'Reset' }));

        expect(screen.queryByTestId('tile-fields-count')).not.toBeInTheDocument();
    });

    it('shows a dot instead of the text and count when compact', () => {
        storeFields('c-compact', ['tag:t1']);
        renderMenu('c-compact', true);

        const trigger = screen.getByTestId('tile-fields-trigger');
        expect(trigger.textContent?.trim()).toBe('');
        expect(screen.getByTestId('tile-fields-changed-dot')).toBeInTheDocument();
        expect(screen.queryByTestId('tile-fields-count')).not.toBeInTheDocument();
        expect(trigger).toHaveAttribute('aria-label', 'Show on thumbnails, 1 field shown');
    });

    it('shows no dot when compact and the grid shows its default', () => {
        renderMenu('c-compact-default', true);

        expect(screen.queryByTestId('tile-fields-changed-dot')).not.toBeInTheDocument();
    });
});
