import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/svelte';
import '@testing-library/jest-dom';
import TileFieldMarker from './TileFieldMarker.svelte';

describe('TileFieldMarker', () => {
    it('draws the tag icon for a tag', () => {
        const { container } = render(TileFieldMarker, { props: { kind: 'tag' } });

        expect(container.querySelector('svg.lucide-tag')).toBeInTheDocument();
    });

    it('draws the layers icon for a source', () => {
        const { container } = render(TileFieldMarker, { props: { kind: 'source', name: 'gt' } });

        expect(container.querySelector('svg.lucide-layers')).toBeInTheDocument();
    });

    it('draws a color dot for a named class and a mixed dot for the generic one', () => {
        const named = render(TileFieldMarker, { props: { kind: 'class', name: 'car' } });
        const generic = render(TileFieldMarker, { props: { kind: 'class' } });

        expect(named.container.querySelector('span.rounded-full')).toBeInTheDocument();
        expect(generic.container.querySelector('span.bg-gradient-to-br')).toBeInTheDocument();
    });

    it('draws a hash for metadata', () => {
        const { container } = render(TileFieldMarker, { props: { kind: 'metadata' } });

        expect(container).toHaveTextContent('#');
    });
});
