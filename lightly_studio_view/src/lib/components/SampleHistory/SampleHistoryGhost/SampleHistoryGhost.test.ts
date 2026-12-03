import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/svelte';
import SampleHistoryGhostHarness from './SampleHistoryGhostHarness.svelte';

const BOX = { kind: 'box', x: 10, y: 20, width: 30, height: 40 } as const;

describe('SampleHistoryGhost', () => {
    it('draws the old box dashed', () => {
        const { container } = render(SampleHistoryGhostHarness, {
            props: { ghost: { ...BOX, isCreate: false } }
        });

        const rect = container.querySelector('rect');
        expect(rect).toHaveAttribute('x', '10');
        expect(rect).toHaveAttribute('stroke-dasharray');
    });

    it('draws a created box solid', () => {
        const { container } = render(SampleHistoryGhostHarness, {
            props: { ghost: { ...BOX, isCreate: true } }
        });

        expect(container.querySelector('rect')).not.toHaveAttribute('stroke-dasharray');
    });

    it('draws a polygon as a path', () => {
        const polygons: Array<Array<[number, number]>> = [
            [
                [0, 0],
                [10, 0],
                [10, 10]
            ]
        ];
        const { container } = render(SampleHistoryGhostHarness, {
            props: { ghost: { kind: 'polygon', polygons, isCreate: false } }
        });

        expect(container.querySelector('path')).toBeInTheDocument();
    });

    it('draws nothing without a ghost', () => {
        const { container } = render(SampleHistoryGhostHarness, { props: { ghost: null } });

        expect(container.querySelector('rect, path')).toBeNull();
    });
});
