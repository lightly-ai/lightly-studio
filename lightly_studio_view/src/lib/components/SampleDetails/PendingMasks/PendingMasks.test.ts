import { render } from '@testing-library/svelte';
import { flushSync } from 'svelte';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { IMAGE_ADJUSTMENT_DEFAULTS } from '#lib/constants.ts';
import { useCustomLabelColors, useGlobalStorage } from '#lib/hooks/index.ts';
import { useHideAnnotations } from '#lib/hooks/useHideAnnotations.ts';
import { getColorByLabel, stripAlpha } from '#lib/utils/index.ts';
import { mockAnnotationContext } from '../maskToolTestFixtures.svelte';
import PendingMasks from './PendingMasks.svelte';

// Each rendered mask shows which RLE and color it was drawn from.
const rasterizedMask = (segmentation: number[], colorFill: string) =>
    `mask:${segmentation.join(',')}:${colorFill}`;

// The RLE rasterisation needs a real canvas.
vi.mock(
    '#lib/components/SampleAnnotation/SampleAnnotationSegmentationRLE/calculateBinaryMaskFromRLE/calculateBinaryMaskFromRLE.ts',
    () => ({
        default: (segmentation: number[], _width: number, colorFill: string) => ({
            dataUrl: rasterizedMask(segmentation, colorFill),
            height: 2
        })
    })
);
vi.mock('#lib/contexts/SampleDetailsAnnotation.svelte.ts', async () => {
    const fixtures = await import('../maskToolTestFixtures.svelte');
    return { useAnnotationLabelContext: () => ({ context: fixtures.mockAnnotationContext }) };
});
vi.mock('#lib/hooks/useHideAnnotations.ts', async () => {
    const { writable } = await import('svelte/store');
    const isHidden = writable(false);
    return { useHideAnnotations: () => ({ isHidden }) };
});

const pendingMasks = [
    { id: 'mask-cat', labelName: 'cat', rle: [0, 4] },
    { id: 'mask-dog', labelName: 'dog', rle: [1, 3] }
];

describe('PendingMasks', () => {
    const { maskOpacity } = useGlobalStorage();
    const { isHidden } = useHideAnnotations();
    const customLabelColors = useCustomLabelColors();
    const shownMasks = (container: HTMLElement) =>
        [...container.querySelectorAll('image')].map((image) => ({
            href: image.getAttribute('href'),
            opacity: Number(image.getAttribute('opacity'))
        }));

    afterEach(() => {
        maskOpacity.set(IMAGE_ADJUSTMENT_DEFAULTS.maskOpacity);
        customLabelColors.reset();
        isHidden.set(false);
        mockAnnotationContext.isDrawing = false;
        mockAnnotationContext.annotationId = null;
    });

    it('draws each pending mask in the color of its class', () => {
        maskOpacity.set(0.8);
        customLabelColors.setCustomColor('dog', 'rgb(0, 255, 0)', 0.5);

        const { container } = render(PendingMasks, { props: { pendingMasks, width: 2 } });

        expect(shownMasks(container)).toEqual([
            {
                href: rasterizedMask([0, 4], stripAlpha(getColorByLabel('cat').color)),
                opacity: 0.8
            },
            { href: rasterizedMask([1, 3], 'rgb(0, 255, 0)'), opacity: 0.4 }
        ]);
    });

    it('hides the pending mask being drawn, and all of them when annotations are hidden', () => {
        mockAnnotationContext.isDrawing = true;
        mockAnnotationContext.annotationId = 'mask-cat';

        const { container } = render(PendingMasks, { props: { pendingMasks, width: 2 } });
        const shownHrefs = () => shownMasks(container).map(({ href }) => href);
        expect(shownHrefs()).toEqual([
            rasterizedMask([1, 3], stripAlpha(getColorByLabel('dog').color))
        ]);

        isHidden.set(true);
        flushSync();
        expect(shownHrefs()).toEqual([]);
    });
});
