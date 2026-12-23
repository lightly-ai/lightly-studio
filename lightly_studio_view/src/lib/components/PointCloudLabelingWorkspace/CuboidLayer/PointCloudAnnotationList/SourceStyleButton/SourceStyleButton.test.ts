import { fireEvent, render, screen } from '@testing-library/svelte';
import { get } from 'svelte/store';
import { beforeEach, describe, expect, it } from 'vitest';
import {
    setSourceStyleDataset,
    useSourceStyles
} from '#lib/components/PointCloudLabelingWorkspace/useSourceStyles/index.ts';
import SourceStyleButton from './SourceStyleButton.svelte';

let datasetCounter = 0;

const getStyles = () => get(useSourceStyles().sourceStylesStore);

const openPopover = async () => {
    render(SourceStyleButton, { props: { sourceName: 'pred' } });
    await fireEvent.click(screen.getByRole('button', { name: 'Source style' }));
};

describe('SourceStyleButton', () => {
    beforeEach(() => {
        localStorage.clear();
        setSourceStyleDataset(`source-style-button-${datasetCounter++}`);
    });

    it('shows the line style and opacity controls', async () => {
        await openPopover();

        expect(screen.getByRole('button', { name: 'Solid' })).toHaveAttribute(
            'aria-pressed',
            'true'
        );
        expect(screen.getByRole('slider', { name: 'Opacity' })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Reset source style' })).toBeDisabled();
    });

    it('saves a dashed line style and resets it', async () => {
        await openPopover();

        await fireEvent.click(screen.getByRole('button', { name: 'Dashed' }));
        expect(getStyles().pred).toEqual({ lineStyle: 'dashed', opacity: 1 });
        expect(screen.getByRole('button', { name: 'Dashed' })).toHaveAttribute(
            'aria-pressed',
            'true'
        );

        await fireEvent.click(screen.getByRole('button', { name: 'Reset source style' }));
        expect(Object.hasOwn(getStyles(), 'pred')).toBe(false);
        expect(screen.getByRole('button', { name: 'Reset source style' })).toBeDisabled();
    });
});
