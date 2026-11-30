import { render, screen } from '@testing-library/svelte';
import { describe, expect, it } from 'vitest';
import TileFieldChip from './TileFieldChip.svelte';

describe('TileFieldChip', () => {
    it('shows the metadata key and its value', () => {
        render(TileFieldChip, {
            props: {
                chip: {
                    id: 'metadata:camera',
                    kind: 'metadata',
                    label: 'camera',
                    text: 'cam_03',
                    title: 'camera: cam_03'
                }
            }
        });
        expect(screen.getByText('camera')).toBeInTheDocument();
        expect(screen.getByText('cam_03')).toBeInTheDocument();
    });

    it('truncates the key, then the value, when the chip is too narrow', () => {
        render(TileFieldChip, {
            props: {
                chip: {
                    id: 'metadata:camera',
                    kind: 'metadata',
                    label: 'camera',
                    text: 'cam_03',
                    title: 'camera: cam_03'
                }
            }
        });
        // jsdom has no layout, so the test checks the classes that make the chip truncate.
        expect(screen.getByTestId('tile-field-chip')).toHaveClass('overflow-hidden');
        expect(screen.getByText('camera')).toHaveClass('truncate', 'min-w-0', 'shrink-[100]');
        expect(screen.getByText('cam_03')).toHaveClass('truncate', 'min-w-[2ch]');
    });

    it('colors the border of a source chip with the source color', () => {
        render(TileFieldChip, {
            props: {
                chip: {
                    id: 'source:gt:car',
                    kind: 'source',
                    label: 'Ground truth',
                    text: 'car',
                    title: 'Source Ground truth: car',
                    color: 'rgb(1, 2, 3)'
                }
            }
        });
        expect(screen.getByTestId('tile-field-chip')).toHaveStyle({
            'border-color': 'rgb(1, 2, 3)'
        });
    });

    it('colors the dot of a class chip with the class color', () => {
        const { container } = render(TileFieldChip, {
            props: {
                chip: {
                    id: 'class:car',
                    kind: 'class',
                    text: 'car',
                    title: 'Class: car',
                    color: 'rgb(4, 5, 6)'
                }
            }
        });
        expect(container.querySelector('span.rounded-full')).toHaveStyle({
            'background-color': 'rgb(4, 5, 6)'
        });
    });
});
