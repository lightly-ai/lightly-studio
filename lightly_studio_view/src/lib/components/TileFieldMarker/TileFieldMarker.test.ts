import { render } from '@testing-library/svelte';
import { describe, expect, it } from 'vitest';
import { TileFieldMarker } from './index';

describe('TileFieldMarker', () => {
    it('marks each field kind with its own marker', () => {
        const markerOf = (kind: 'class' | 'source' | 'tag' | 'metadata' | 'filename') =>
            render(TileFieldMarker, { props: { kind } }).container;

        expect(markerOf('class').querySelector('.rounded-full')).toBeInTheDocument();
        expect(markerOf('source').querySelector('.lucide-layers')).toBeInTheDocument();
        expect(markerOf('tag').querySelector('.lucide-tag')).toBeInTheDocument();
        expect(markerOf('filename').querySelector('.lucide-file-text')).toBeInTheDocument();
        expect(markerOf('metadata')).toHaveTextContent('#');
    });
});
