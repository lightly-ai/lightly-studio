import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/svelte';
import { get } from 'svelte/store';
import '@testing-library/jest-dom';
import { useAnnotationCollectionsFilter } from '$lib/hooks/useAnnotationCollectionsFilter/useAnnotationCollectionsFilter';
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

    it('lists the shown fields first, with a count and a Clear link', async () => {
        useTileFields().toggleTileField('c-showing', 'metadata:camera');
        useTileFields().toggleTileField('c-showing', 'tag:t1');
        renderMenu('c-showing');

        await fireEvent.click(screen.getByTestId('tile-fields-trigger'));

        const showing = screen.getByTestId('tile-fields-showing');
        expect(within(showing).getByText('Showing on tiles (2)')).toBeInTheDocument();
        expect(within(showing).getByText('camera')).toBeInTheDocument();
        expect(within(showing).getByText('train')).toBeInTheDocument();
    });

    it('has no Showing group while nothing is shown', async () => {
        renderMenu('c-showing-none');

        await fireEvent.click(screen.getByTestId('tile-fields-trigger'));

        expect(screen.queryByTestId('tile-fields-showing')).not.toBeInTheDocument();
    });

    it('does not add a row ticked while open to the Showing group until the next open', async () => {
        renderMenu('c-snapshot');

        await fireEvent.click(screen.getByTestId('tile-fields-trigger'));
        await fireEvent.click(screen.getByText('location'));
        expect(screen.queryByTestId('tile-fields-showing')).not.toBeInTheDocument();

        await fireEvent.keyDown(document.body, { key: 'Escape' });
        await fireEvent.click(screen.getByTestId('tile-fields-trigger'));

        expect(screen.getByText('Showing on tiles (1)')).toBeInTheDocument();
    });

    it('clears the fields of the collection with Clear', async () => {
        useTileFields().toggleTileField('c-clear', 'metadata:camera');
        renderMenu('c-clear');

        await fireEvent.click(screen.getByTestId('tile-fields-trigger'));
        await fireEvent.click(screen.getByRole('button', { name: 'Clear' }));

        expect(get(useTileFields().tileFields)['c-clear']).toEqual([]);
        expect(screen.queryByTestId('tile-fields-showing')).not.toBeInTheDocument();
        expect(screen.queryByTestId('tile-fields-active-dot')).not.toBeInTheDocument();
    });

    it('puts the active dot on the button icon', () => {
        useTileFields().toggleTileField('c-dot', 'tag:t1');
        renderMenu('c-dot');

        const dot = screen.getByTestId('tile-fields-active-dot');
        expect(dot.parentElement).toContainElement(
            screen.getByTestId('tile-fields-trigger').querySelector('svg')
        );
    });

    it('draws the kind marker of a tag row and of a source row', async () => {
        // Sources have a color while several are visible.
        useAnnotationCollectionsFilter().setSelectedCollectionIds(['s1', 's2']);
        renderMenu('c-marker');

        await fireEvent.click(screen.getByTestId('tile-fields-trigger'));

        const tagRow = screen.getByText('train').closest('label')!;
        const sourceRow = screen.getByText('model_v1').closest('label')!;
        expect(tagRow.querySelector('svg.lucide-tag')).toBeInTheDocument();
        expect(sourceRow.querySelector('svg.lucide-layers')).toBeInTheDocument();
        expect(sourceRow.querySelector('span.rounded-sm')).toBeInTheDocument();
    });

    it('draws the mixed marker for the Classes row', async () => {
        renderMenu('c-classes');

        await fireEvent.click(screen.getByTestId('tile-fields-trigger'));

        const classesRow = screen.getByText('Classes').closest('label')!;
        expect(classesRow.querySelector('span.bg-gradient-to-br')).toBeInTheDocument();
    });

    it('hides the text but keeps the aria-label when compact', () => {
        renderMenu('c-compact', true);

        const trigger = screen.getByTestId('tile-fields-trigger');
        expect(trigger).not.toHaveTextContent('Show on tiles');
        expect(trigger).toHaveAttribute('aria-label', 'Show on tiles');
    });
});
