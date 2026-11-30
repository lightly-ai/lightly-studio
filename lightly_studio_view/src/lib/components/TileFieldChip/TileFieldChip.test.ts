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
});
