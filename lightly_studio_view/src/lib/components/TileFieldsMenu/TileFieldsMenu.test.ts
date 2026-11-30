import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import { get } from 'svelte/store';
import '@testing-library/jest-dom';
import { useTileFields } from '$lib/hooks/useTileFields/useTileFields';
import { getTileFieldOptions } from './getTileFieldOptions';
import TileFieldsMenu from './TileFieldsMenu.svelte';

const groups = getTileFieldOptions({
    tags: [{ tag_id: 't1', name: 'train' }],
    sources: [{ id: 's1', name: 'model_v1' }],
    metadataKeys: ['camera', 'location']
});

const renderMenu = (collectionId: string, compact = false) =>
    render(TileFieldsMenu, { props: { collectionId, groups, compact } });

describe('TileFieldsMenu', () => {
    it('shows the label and no dot while no field is shown', () => {
        renderMenu('c-none');

        expect(screen.getByTestId('tile-fields-trigger')).toHaveTextContent('Show on tiles');
        expect(screen.queryByTestId('tile-fields-active-dot')).not.toBeInTheDocument();
    });

    it('ticks a row for the collection and shows the dot', async () => {
        renderMenu('c-tick');

        await fireEvent.click(screen.getByTestId('tile-fields-trigger'));
        await fireEvent.click(screen.getByText('location'));

        expect(get(useTileFields().tileFields)['c-tick']).toEqual(['metadata:location']);
        expect(screen.getByTestId('tile-fields-active-dot')).toBeInTheDocument();
    });

    it('shows no dot for a stored field that no longer exists', () => {
        useTileFields().toggleTileField('c-stale', 'tag:gone');

        renderMenu('c-stale');

        expect(screen.queryByTestId('tile-fields-active-dot')).not.toBeInTheDocument();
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
    });

    it('hides the text but keeps the aria-label when compact', () => {
        renderMenu('c-compact', true);

        const trigger = screen.getByTestId('tile-fields-trigger');
        expect(trigger).not.toHaveTextContent('Show on tiles');
        expect(trigger).toHaveAttribute('aria-label', 'Show on tiles');
    });
});
