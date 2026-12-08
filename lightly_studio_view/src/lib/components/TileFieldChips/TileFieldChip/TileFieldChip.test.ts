import { render, screen } from '@testing-library/svelte';
import { describe, expect, it } from 'vitest';
import TileFieldChip from './TileFieldChip.svelte';

describe('TileFieldChip', () => {
    it('shows the metadata key and its value', () => {
        render(TileFieldChip, {
            props: {
                chip: {
                    kind: 'metadata',
                    label: 'camera',
                    text: 'cam_03'
                }
            }
        });
        expect(screen.getByText('camera')).toBeInTheDocument();
        expect(screen.getByText('cam_03')).toBeInTheDocument();
    });

    it('fills a class chip with the class color and its text color', () => {
        render(TileFieldChip, {
            props: {
                chip: {
                    kind: 'class',
                    text: 'car',
                    color: 'rgb(4, 5, 6)',
                    textColor: 'rgb(251, 250, 249)'
                }
            }
        });
        expect(screen.getByTestId('tile-field-chip')).toHaveStyle({
            'background-color': 'rgb(4, 5, 6)',
            color: 'rgb(251, 250, 249)'
        });
    });

    it('marks a source chip with the source icon', () => {
        const { container } = render(TileFieldChip, {
            props: { chip: { kind: 'source', label: 'Predictions', text: 'car' } }
        });
        expect(container.querySelector('.lucide-layers')).toBeInTheDocument();
    });
});
