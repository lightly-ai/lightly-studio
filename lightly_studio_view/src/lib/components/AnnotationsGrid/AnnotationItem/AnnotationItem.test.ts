import { render, screen } from '@testing-library/svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import { useAnnotationClassVisibility } from '#lib/hooks/index.ts';
import { useCustomLabelColors } from '#lib/hooks/useCustomLabelColors.ts';
import { useHideAnnotations } from '#lib/hooks/useHideAnnotations.ts';
import AnnotationItem from './AnnotationItem.svelte';

vi.mock('#lib/components/index.ts', async () => {
    const module = await import('./AnnotationCanvasMock.test.svelte');
    return { AnnotationCanvas: module.default };
});

const createSegmentationAnnotation = (): AnnotationView =>
    ({
        sample_id: 'annotation-1',
        annotation_type: 'segmentation_mask',
        annotation_label: { annotation_label_name: 'car' },
        segmentation_details: {
            x: 100,
            y: 200,
            width: 400,
            height: 200,
            segmentation_mask: [0, 1]
        }
    }) as AnnotationView;

const defaultProps = {
    annotation: createSegmentationAnnotation(),
    containerWidth: 200,
    containerHeight: 100,
    showLabel: false,
    sample: { width: 1000, height: 800, url: '/image.jpg' }
};

describe('AnnotationItem', () => {
    beforeEach(() => {
        useAnnotationClassVisibility().hiddenClassNamesStore.set([]);
        useHideAnnotations().isHidden.set(false);
        useCustomLabelColors().clearCustomColors();
    });

    afterEach(() => {
        vi.clearAllMocks();
    });

    it('passes the padded annotation crop and tile dimensions to the canvas', () => {
        render(AnnotationItem, { props: defaultProps });

        expect(screen.getByTestId('mock-annotation-canvas')).toHaveAttribute(
            'data-source-crop',
            JSON.stringify({ x: 80, y: 180, width: 440, height: 240 })
        );
        expect(screen.getByTestId('mock-annotation-canvas')).toHaveAttribute(
            'data-output-width',
            '200'
        );
        expect(screen.getByTestId('mock-annotation-canvas')).toHaveAttribute(
            'data-output-height',
            '100'
        );
        expect(screen.getByTestId('mock-annotation-canvas')).toHaveAttribute(
            'data-object-fit',
            'contain'
        );
    });

    it('keeps the custom segmentation color and alpha independent', () => {
        useCustomLabelColors().setCustomColor('car', '#123456', 0.65);

        render(AnnotationItem, { props: { ...defaultProps, showLabel: true } });

        expect(screen.getByTestId('mock-annotation-canvas')).toHaveAttribute(
            'data-color',
            'rgba(18, 52, 86, 0.26)'
        );
        expect(screen.getByTestId('mock-annotation-canvas')).toHaveAttribute(
            'data-opacity',
            '0.65'
        );
        expect(screen.getByText('car').parentElement).toHaveStyle({
            backgroundColor: 'rgba(18, 52, 86, 0.26)'
        });
    });

    it('hides annotations when their class is hidden', () => {
        useAnnotationClassVisibility().hiddenClassNamesStore.set(['car']);

        const { container } = render(AnnotationItem, { props: defaultProps });

        expect(screen.getByTestId('mock-annotation-canvas').parentElement).toHaveClass('invisible');
        expect(container.querySelector('.annotation-box')).toHaveClass('invisible');
    });

    it('draws the polygon on the canvas and hides its box', () => {
        const annotation = {
            sample_id: 'annotation-2',
            annotation_type: 'polygon',
            annotation_label: { annotation_label_name: 'car' },
            polygon_details: {
                x: 100,
                y: 200,
                width: 360,
                height: 160,
                polygons: [
                    [
                        [100, 200],
                        [460, 200],
                        [460, 360]
                    ]
                ]
            }
        } as AnnotationView;

        render(AnnotationItem, { props: { ...defaultProps, annotation, showLabel: true } });

        const canvas = screen.getByTestId('mock-annotation-canvas');
        expect(canvas).toHaveAttribute('data-annotation-type', 'polygon');
        expect(canvas).toHaveAttribute(
            'data-polygons',
            JSON.stringify(annotation.polygon_details!.polygons)
        );
        expect(screen.getByText('car')).toBeInTheDocument();
        // The 200x100 tile shows the 400x200 padded crop at half size.
        expect(screen.getByTestId('annotation-box')).toHaveStyle({
            borderColor: 'transparent',
            width: '180px',
            height: '80px'
        });
    });
});
