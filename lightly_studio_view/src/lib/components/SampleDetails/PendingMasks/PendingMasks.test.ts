import { render } from '@testing-library/svelte';
import { flushSync } from 'svelte';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { IMAGE_ADJUSTMENT_DEFAULTS } from '$lib/constants';
import { useCustomSourceColors, useGlobalStorage } from '$lib/hooks';
import { useCustomLabelColors } from '$lib/hooks/useCustomLabelColors';
import { useHideAnnotations } from '$lib/hooks/useHideAnnotations';
import { getColorByLabel, stripAlpha } from '$lib/utils';
import { mockAnnotationContext } from '../maskToolTestFixtures.svelte';
import PendingMasks from './PendingMasks.svelte';

const { calculateMask } = vi.hoisted(() => ({
    calculateMask: vi.fn<
        (
            segmentation: number[],
            width: number,
            colorFill: string
        ) => {
            dataUrl: string;
            height: number;
        }
    >(() => ({ dataUrl: 'data:image/png;base64,', height: 2 }))
}));

// The RLE rasterisation needs a real canvas.
vi.mock(
    '$lib/components/SampleAnnotation/SampleAnnotationSegmentationRLE/calculateBinaryMaskFromRLE/calculateBinaryMaskFromRLE',
    () => ({ default: calculateMask })
);
vi.mock('$lib/contexts/SampleDetailsAnnotation.svelte', async () => {
    const fixtures = await import('../maskToolTestFixtures.svelte');
    return { useAnnotationLabelContext: () => ({ context: fixtures.mockAnnotationContext }) };
});
vi.mock('$lib/hooks/useAnnotationCollectionsFilter/useAnnotationCollectionsFilter', async () => {
    const { readable } = await import('svelte/store');
    const collectionIdToName = readable({ 'source-gt': 'Ground truth' });
    return { useAnnotationCollectionsFilter: () => ({ collectionIdToName }) };
});
vi.mock('$lib/hooks/useHideAnnotations', async () => {
    const { writable } = await import('svelte/store');
    const isHidden = writable(false);
    return { useHideAnnotations: () => ({ isHidden }) };
});

const pendingMasks = [
    { id: 'mask-cat', labelName: 'cat', collectionId: 'source-gt', rle: [0, 4] },
    { id: 'mask-dog', labelName: 'dog', collectionId: null, rle: [1, 3] }
];
const defaultProps = { pendingMasks, width: 2, colorBySource: false };

describe('PendingMasks', () => {
    const { maskOpacity } = useGlobalStorage();
    const { isHidden } = useHideAnnotations();
    const customLabelColors = useCustomLabelColors();
    const customSourceColors = useCustomSourceColors();
    const shownOpacities = (container: HTMLElement) =>
        [...container.querySelectorAll('image')].map((image) =>
            Number(image.getAttribute('opacity'))
        );

    afterEach(() => {
        calculateMask.mockClear();
        maskOpacity.set(IMAGE_ADJUSTMENT_DEFAULTS.maskOpacity);
        customLabelColors.reset();
        customSourceColors.clearCustomColors();
        isHidden.set(false);
        mockAnnotationContext.isDrawing = false;
        mockAnnotationContext.annotationId = null;
    });

    it('draws each pending mask in the color of its class', () => {
        maskOpacity.set(0.8);
        customLabelColors.setCustomColor('dog', 'rgb(0, 255, 0)', 0.5);

        const { container } = render(PendingMasks, { props: defaultProps });

        expect(calculateMask.mock.calls).toEqual([
            [[0, 4], 2, stripAlpha(getColorByLabel('cat').color)],
            [[1, 3], 2, 'rgb(0, 255, 0)']
        ]);
        expect(shownOpacities(container)).toEqual([0.8, 0.4]);
    });

    it('draws a pending mask in the color of its source when masks are colored by source', () => {
        maskOpacity.set(0.8);
        customSourceColors.setCustomColor('Ground truth', 'rgb(255, 0, 0)', 0.25);

        const { container } = render(PendingMasks, {
            props: { ...defaultProps, colorBySource: true }
        });

        // A mask whose source is not known yet keeps the color of its class.
        expect(calculateMask.mock.calls).toEqual([
            [[0, 4], 2, 'rgb(255, 0, 0)'],
            [[1, 3], 2, stripAlpha(getColorByLabel('dog').color)]
        ]);
        expect(shownOpacities(container)).toEqual([0.2, 0.8]);
    });

    it('hides the pending mask being drawn, and all of them when annotations are hidden', () => {
        mockAnnotationContext.isDrawing = true;
        mockAnnotationContext.annotationId = 'mask-cat';

        const { container } = render(PendingMasks, { props: defaultProps });
        expect(calculateMask.mock.calls.map(([rle]) => rle)).toEqual([[1, 3]]);

        isHidden.set(true);
        flushSync();
        expect(container.querySelectorAll('image')).toHaveLength(0);
    });
});
