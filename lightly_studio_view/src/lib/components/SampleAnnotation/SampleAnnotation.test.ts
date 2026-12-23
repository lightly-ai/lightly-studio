import { fireEvent, render, screen, within } from '@testing-library/svelte';
import type { ComponentProps } from 'svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useCustomLabelColors } from '#lib/hooks/useCustomLabelColors.ts';
import { useCustomSourceColors } from '#lib/hooks/index.ts';
import { useAnnotationCollectionsFilter } from '#lib/hooks/useAnnotationCollectionsFilter/useAnnotationCollectionsFilter.ts';
import { getColorByLabel, getColorBySource, withAlpha } from '#lib/utils/index.ts';
import SampleAnnotation from './SampleAnnotation.svelte';
import SelectableSampleAnnotationHarness from './SelectableSampleAnnotationHarness.test.svelte';

const BASE_ANNOTATION_FIELDS = {
    parent_sample_id: 'parent-sample-1',
    annotation_collection_id: 'collection-1',
    created_at: new Date('1970-01-01T00:00:00.000Z')
} satisfies Pick<
    ComponentProps<typeof SampleAnnotation>['annotation'],
    'parent_sample_id' | 'annotation_collection_id' | 'created_at'
>;

const createSegmentationMaskAnnotation = (): ComponentProps<
    typeof SampleAnnotation
>['annotation'] =>
    ({
        ...BASE_ANNOTATION_FIELDS,
        sample_id: 'instance-segmentation-1',
        annotation_type: 'segmentation_mask',
        annotation_label: { annotation_label_name: 'person' },
        segmentation_details: {
            x: 1,
            y: 2,
            width: 10,
            height: 12
        }
    }) satisfies ComponentProps<typeof SampleAnnotation>['annotation'];

// The factory above has no `segmentation_mask`, so the component renders no
// mask image for it. This one carries one, which is what makes the mask
// <image> - and therefore its opacity - observable.
const createSegmentationMaskAnnotationWithMask = (): ComponentProps<
    typeof SampleAnnotation
>['annotation'] =>
    ({
        ...createSegmentationMaskAnnotation(),
        segmentation_details: {
            x: 1,
            y: 2,
            width: 10,
            height: 12,
            segmentation_mask: [0, 4, 2, 4]
        }
    }) satisfies ComponentProps<typeof SampleAnnotation>['annotation'];

const createPolygonAnnotation = (): ComponentProps<typeof SampleAnnotation>['annotation'] =>
    ({
        ...BASE_ANNOTATION_FIELDS,
        sample_id: 'polygon-1',
        annotation_type: 'polygon',
        annotation_label: { annotation_label_name: 'car' },
        polygon_details: {
            x: 1,
            y: 2,
            width: 10,
            height: 12,
            polygons: [
                [
                    [1, 2],
                    [11, 2],
                    [11, 14]
                ]
            ]
        }
    }) satisfies ComponentProps<typeof SampleAnnotation>['annotation'];

const polygonProps = { annotation: createPolygonAnnotation(), imageWidth: 100 };

const createObjectDetectionAnnotation = (): ComponentProps<typeof SampleAnnotation>['annotation'] =>
    ({
        ...BASE_ANNOTATION_FIELDS,
        sample_id: 'object-detection-1',
        annotation_type: 'object_detection',
        annotation_label: { annotation_label_name: 'car' },
        object_detection_details: {
            x: 1,
            y: 2,
            width: 10,
            height: 12
        }
    }) satisfies ComponentProps<typeof SampleAnnotation>['annotation'];

describe('SampleAnnotation', () => {
    let originalGetBBox: PropertyDescriptor | undefined;

    beforeEach(() => {
        originalGetBBox = Object.getOwnPropertyDescriptor(SVGElement.prototype, 'getBBox');
        Object.defineProperty(SVGElement.prototype, 'getBBox', {
            configurable: true,
            value: () => ({ x: 0, y: 0, width: 30, height: 12 })
        });
    });

    afterEach(() => {
        if (originalGetBBox !== undefined) {
            Object.defineProperty(SVGElement.prototype, 'getBBox', originalGetBBox);
            return;
        }

        Reflect.deleteProperty(SVGElement.prototype, 'getBBox');
    });

    it('hides instance-segmentation label when bounding boxes are hidden', () => {
        render(SampleAnnotation, {
            props: {
                annotation: createSegmentationMaskAnnotation(),
                imageWidth: 100,
                showLabel: true,
                showBoundingBox: false
            }
        });

        expect(screen.queryByTestId('svg-annotation-text')).not.toBeInTheDocument();
    });

    it('selects an instance-segmentation mask on a click on it when bounding boxes are hidden', async () => {
        const onSelect = vi.fn();
        const annotation = createSegmentationMaskAnnotationWithMask();
        render(SelectableSampleAnnotationHarness, {
            props: {
                annotation,
                imageWidth: 100,
                prerenderedDataUrl: 'data:image/png;base64,iVBORw0KGgo=',
                prerenderedHeight: 12,
                onSelect
            }
        });

        await fireEvent.click(screen.getByTestId('annotation_mask_hit_area'));

        expect(onSelect).toHaveBeenCalledWith(annotation.sample_id);
    });

    it('shows instance-segmentation label when bounding boxes are shown', () => {
        render(SampleAnnotation, {
            props: {
                annotation: createSegmentationMaskAnnotation(),
                imageWidth: 100,
                showLabel: true,
                showBoundingBox: true
            }
        });

        expect(screen.getByTestId('svg-annotation-text')).toHaveTextContent('person');
    });

    it('shows instance-segmentation label when bounding-box visibility is omitted', () => {
        render(SampleAnnotation, {
            props: {
                annotation: createSegmentationMaskAnnotation(),
                imageWidth: 100,
                showLabel: true
            }
        });

        expect(screen.getByTestId('svg-annotation-text')).toHaveTextContent('person');
    });

    it('appends confidence to the canvas label when confidence is set', () => {
        render(SampleAnnotation, {
            props: {
                annotation: { ...createObjectDetectionAnnotation(), confidence: 0.87 },
                imageWidth: 100,
                showLabel: true
            }
        });

        expect(screen.getByTestId('svg-annotation-text')).toHaveTextContent('car (0.87)');
    });

    it('does not show confidence in the canvas label when confidence is null', () => {
        render(SampleAnnotation, {
            props: {
                annotation: { ...createObjectDetectionAnnotation(), confidence: null },
                imageWidth: 100,
                showLabel: true
            }
        });

        expect(screen.getByTestId('svg-annotation-text')).toHaveTextContent('car');
        expect(screen.getByTestId('svg-annotation-text')).not.toHaveTextContent('(');
    });

    it('draws a polygon outline instead of a box, also in edit mode', () => {
        render(SampleAnnotation, {
            props: {
                ...polygonProps,
                isResizable: true,
                constraintBox: { x: 0, y: 0, width: 100, height: 100 },
                showBoundingBox: true
            }
        });

        expect(screen.getByTestId('annotation_polygon_part')).toHaveAttribute(
            'd',
            'M1 2L11 2L11 14Z'
        );
        expect(screen.queryByTestId('annotation_box')).not.toBeInTheDocument();
        expect(screen.queryByTestId('resize-handle-nw')).not.toBeInTheDocument();
    });

    it('fills each part as its own evenodd path inside one polygon group', () => {
        const annotation = {
            ...createPolygonAnnotation(),
            polygon_details: {
                x: 0,
                y: 0,
                width: 30,
                height: 30,
                polygons: [
                    [
                        [1, 2],
                        [11, 2],
                        [11, 14]
                    ],
                    [
                        [20, 20],
                        [30, 20],
                        [30, 30]
                    ]
                ]
            }
        } satisfies ComponentProps<typeof SampleAnnotation>['annotation'];
        render(SampleAnnotation, { props: { ...polygonProps, annotation } });

        const polygon = screen.getByTestId('annotation_polygon');
        expect(polygon).toHaveAttribute('fill-rule', 'evenodd');
        const partPaths = within(polygon).getAllByTestId('annotation_polygon_part');
        expect(partPaths.map((partPath) => partPath.getAttribute('d'))).toEqual([
            'M1 2L11 2L11 14Z',
            'M20 20L30 20L30 30Z'
        ]);
    });

    it('keeps a self-crossing part as one evenodd path', () => {
        // The pentagram center has winding 2: nonzero fills it, evenodd does not.
        const annotation = {
            ...createPolygonAnnotation(),
            polygon_details: {
                x: 0,
                y: 0,
                width: 4,
                height: 4,
                polygons: [
                    [
                        [2, 0],
                        [3.2, 4],
                        [0, 1.5],
                        [4, 1.5],
                        [0.8, 4]
                    ]
                ]
            }
        } satisfies ComponentProps<typeof SampleAnnotation>['annotation'];
        render(SampleAnnotation, { props: { ...polygonProps, annotation } });

        expect(screen.getByTestId('annotation_polygon')).toHaveAttribute('fill-rule', 'evenodd');
        expect(screen.getByTestId('annotation_polygon_part')).toHaveAttribute(
            'd',
            'M2 0L3.2 4L0 1.5L4 1.5L0.8 4Z'
        );
    });

    it('draws the polygon when bounding boxes are hidden', () => {
        render(SampleAnnotation, {
            props: {
                ...polygonProps,
                showBoundingBox: false
            }
        });

        expect(screen.getByTestId('annotation_polygon')).toBeInTheDocument();
    });

    it('shows the polygon label at the top-left of its box', () => {
        // The first vertex differs from the box corner (1, 2), so the label
        // position tells the two apart.
        const annotation = {
            ...createPolygonAnnotation(),
            polygon_details: {
                x: 1,
                y: 2,
                width: 10,
                height: 12,
                polygons: [
                    [
                        [11, 2],
                        [11, 14],
                        [1, 14]
                    ]
                ]
            }
        } satisfies ComponentProps<typeof SampleAnnotation>['annotation'];
        render(SampleAnnotation, {
            props: { ...polygonProps, annotation, showLabel: true }
        });

        const labelText = screen.getByTestId('svg-annotation-text');
        expect(labelText).toHaveTextContent('car');
        expect(labelText.closest('g')).toHaveAttribute('transform', 'translate(1, 2)');
    });

    it('dims a disabled polygon and clears the fill of an active one', async () => {
        const { rerender } = render(SampleAnnotation, {
            props: { ...polygonProps, highlight: 'disabled' }
        });

        expect(screen.getByTestId('annotation_polygon')).toHaveAttribute(
            'stroke',
            withAlpha(getColorByLabel('car', 1).color, 0.1)
        );

        await rerender({ ...polygonProps, highlight: 'active' });

        expect(screen.getByTestId('annotation_polygon')).toHaveAttribute(
            'fill',
            withAlpha(getColorByLabel('car', 0.4).color, 0)
        );
    });

    it('selects a polygon when the user clicks it', async () => {
        const onSelect = vi.fn();
        render(SelectableSampleAnnotationHarness, {
            props: {
                ...polygonProps,
                prerenderedDataUrl: 'data:image/png;base64,iVBORw0KGgo=',
                prerenderedHeight: 12,
                onSelect
            }
        });

        await fireEvent.click(screen.getByTestId('annotation_polygon'));

        expect(onSelect).toHaveBeenCalledWith('polygon-1');
    });

    it('keeps object-detection label visible when bounding boxes are hidden', () => {
        render(SampleAnnotation, {
            props: {
                annotation: createObjectDetectionAnnotation(),
                imageWidth: 100,
                showLabel: true,
                showBoundingBox: false
            }
        });

        expect(screen.getByTestId('svg-annotation-text')).toHaveTextContent('car');
    });

    describe('coloring by source', () => {
        const { setSelectedCollectionIds, setCollectionIdToName } =
            useAnnotationCollectionsFilter();

        // The factory annotation belongs to 'collection-1' (named "Predictions" below)
        // and has the label 'car'.
        const sourceColor = getColorBySource('Predictions', 1).color;
        const labelColor = getColorByLabel('car', 1).color;

        afterEach(() => {
            setSelectedCollectionIds([]);
            setCollectionIdToName({});
            useCustomLabelColors().clearCustomColors();
            useCustomSourceColors().clearCustomColors();
        });

        it('uses distinct colors for the source and the label', () => {
            // Sanity check so the assertions below are meaningful.
            expect(sourceColor).not.toBe(labelColor);
        });

        it('colors by the source name when colorBySource is true', () => {
            setCollectionIdToName({ 'collection-1': 'Predictions' });

            render(SampleAnnotation, {
                props: {
                    annotation: createObjectDetectionAnnotation(),
                    imageWidth: 100,
                    colorBySource: true
                }
            });

            expect(screen.getByTestId('annotation_box')).toHaveAttribute('stroke', sourceColor);
        });

        it('colors a polygon by the source name when colorBySource is true', () => {
            setCollectionIdToName({ 'collection-1': 'Predictions' });

            render(SampleAnnotation, { props: { ...polygonProps, colorBySource: true } });

            expect(screen.getByTestId('annotation_polygon')).toHaveAttribute('stroke', sourceColor);
        });

        it('colors by the label when colorBySource is false, even with multiple sources selected', () => {
            setSelectedCollectionIds(['collection-1', 'collection-2']);
            setCollectionIdToName({ 'collection-1': 'Predictions' });

            render(SampleAnnotation, {
                props: {
                    annotation: createObjectDetectionAnnotation(),
                    imageWidth: 100,
                    colorBySource: false
                }
            });

            expect(screen.getByTestId('annotation_box')).toHaveAttribute('stroke', labelColor);
        });

        it('a class color does not recolor the source in source mode', () => {
            setCollectionIdToName({ 'collection-1': 'Predictions' });
            useCustomLabelColors().setCustomColor('Predictions', '#111111');

            render(SampleAnnotation, {
                props: {
                    annotation: createObjectDetectionAnnotation(),
                    imageWidth: 100,
                    colorBySource: true
                }
            });

            expect(screen.getByTestId('annotation_box')).toHaveAttribute('stroke', sourceColor);
        });

        it('falls back to the global selection rule when colorBySource is omitted', () => {
            setSelectedCollectionIds(['collection-1', 'collection-2']);
            setCollectionIdToName({ 'collection-1': 'Predictions' });

            render(SampleAnnotation, {
                props: { annotation: createObjectDetectionAnnotation(), imageWidth: 100 }
            });

            expect(screen.getByTestId('annotation_box')).toHaveAttribute('stroke', sourceColor);
        });
    });

    describe('opacity when custom label color is absent', () => {
        const { clearCustomColors, setCustomColor } = useCustomLabelColors();

        afterEach(() => {
            clearCustomColors();
        });

        it('renders bounding-box fill-opacity as a valid number when the label has no custom color', () => {
            render(SampleAnnotation, {
                props: { annotation: createObjectDetectionAnnotation(), imageWidth: 100 }
            });

            const opacity = Number(
                screen.getByTestId('annotation_box').getAttribute('fill-opacity')
            );
            expect(isNaN(opacity)).toBe(false);
            expect(opacity).toBe(0.4);
        });

        it('uses custom alpha for bounding-box fill-opacity when label has a custom color', () => {
            setCustomColor('car', '#ff0000', 0.8);

            render(SampleAnnotation, {
                props: { annotation: createObjectDetectionAnnotation(), imageWidth: 100 }
            });

            const opacity = Number(
                screen.getByTestId('annotation_box').getAttribute('fill-opacity')
            );
            expect(opacity).toBeCloseTo(0.32); // 0.8 * 0.4
        });

        it('uses the custom label color and alpha for a polygon', () => {
            setCustomColor('car', '#ff0000', 0.8);

            render(SampleAnnotation, { props: polygonProps });

            const polygon = screen.getByTestId('annotation_polygon');
            expect(polygon).toHaveAttribute('stroke', '#ff0000');
            expect(Number(polygon.getAttribute('fill-opacity'))).toBeCloseTo(0.32); // 0.8 * 0.4
        });

        // The mask image is rendered by SampleAnnotationSegmentationRLE, which
        // takes the data URL as a prop; passing it here keeps these assertions
        // on the opacity alone and off the canvas-backed RLE rasterisation.
        const renderMask = (props: Partial<ComponentProps<typeof SampleAnnotation>> = {}) =>
            render(SampleAnnotation, {
                props: {
                    annotation: createSegmentationMaskAnnotationWithMask(),
                    imageWidth: 100,
                    prerenderedDataUrl: 'data:image/png;base64,iVBORw0KGgo=',
                    prerenderedHeight: 12,
                    ...props
                }
            });

        it('renders segmentation-mask opacity at the default when the label has no custom color', () => {
            const { container } = renderMask();

            const opacity = Number(container.querySelector('image')?.getAttribute('opacity'));
            expect(opacity).toBeCloseTo(0.6);
        });

        it('uses custom alpha for segmentation-mask opacity when label has a custom color', () => {
            setCustomColor('person', '#ff0000', 0.8);

            const { container } = renderMask();

            const opacity = Number(container.querySelector('image')?.getAttribute('opacity'));
            expect(opacity).toBeCloseTo(0.48); // 0.8 * 0.6
        });

        it('hides the segmentation mask when the custom alpha is zero', () => {
            setCustomColor('person', '#ff0000', 0);

            const { container } = renderMask();

            const opacity = Number(container.querySelector('image')?.getAttribute('opacity'));
            expect(opacity).toBe(0);
        });

        it('scales the mask opacity setting by the custom alpha', () => {
            setCustomColor('person', '#ff0000', 0.8);

            const { container } = renderMask({ maskOpacity: 1 });

            const opacity = Number(container.querySelector('image')?.getAttribute('opacity'));
            expect(opacity).toBeCloseTo(0.8); // 0.8 * 1
        });

        it.each([
            { maskOpacity: 1, expected: 0.25 },
            { maskOpacity: 0, expected: 0 }
        ])(
            'dims a disabled mask relative to mask opacity $maskOpacity',
            ({ maskOpacity, expected }) => {
                const { container } = renderMask({ maskOpacity, highlight: 'disabled' });

                const opacity = Number(container.querySelector('image')?.getAttribute('opacity'));
                expect(opacity).toBeCloseTo(expected);
            }
        );
    });
});
