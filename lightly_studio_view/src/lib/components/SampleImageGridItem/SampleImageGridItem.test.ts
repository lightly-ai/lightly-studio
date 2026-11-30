import { render, screen, within } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { writable } from 'svelte/store';
import type { ImageSortExpr } from '$lib/hooks/useImagesInfinite/types';
import type { ImageView } from '$lib/api/lightly_studio_local';
import { useAnnotationCollectionsFilter } from '$lib/hooks/useAnnotationCollectionsFilter/useAnnotationCollectionsFilter';
import { useCustomSourceColors } from '$lib/hooks/useCustomSourceColors';
import SampleImageGridItem from './SampleImageGridItem.svelte';

const imageSortBy = writable<ImageSortExpr[] | null>(null);
vi.mock('$lib/hooks/useImageFilters/useImageFilters', () => ({
    useImageFilters: () => ({ imageSortBy })
}));

vi.mock('..', async () => {
    const [{ default: SampleAnnotations }, { default: SampleImage }] = await Promise.all([
        import('./SampleAnnotations.mock.svelte'),
        import('./Empty.mock.svelte')
    ]);
    return { SampleAnnotations, SampleImage };
});

vi.mock('$lib/components/SampleClassificationPills/SampleClassificationPills.svelte', async () => {
    const module = await import('./Empty.mock.svelte');
    return { default: module.default };
});

describe('SampleImageGridItem', () => {
    beforeEach(() => {
        imageSortBy.set(null);
        useAnnotationCollectionsFilter().setCollectionIdToName({});
        useCustomSourceColors().reset();
    });

    it('marks missing evaluation results and leaves ordinary missing sort values blank', async () => {
        render(SampleImageGridItem, {
            props: {
                sample: { sample_id: 'image-1', annotations: [] } as unknown as ImageView,
                tileWidth: 240,
                tileHeight: 160
            }
        });
        expect(screen.queryByLabelText('No evaluation result')).not.toBeInTheDocument();
        imageSortBy.set([
            {
                source: 'evaluation_metric',
                evaluation_run_name: 'model',
                metric_name: 'fp',
                direction: 'desc'
            }
        ]);
        expect(await screen.findByLabelText('No evaluation result')).toHaveTextContent('—');
    });

    it('bounds annotation rendering to the image tile dimensions', () => {
        render(SampleImageGridItem, {
            props: {
                sample: { sample_id: 'image-1', annotations: [] } as unknown as ImageView,
                objectFit: 'cover',
                tileWidth: 240,
                tileHeight: 160
            }
        });

        expect(screen.getByTestId('mock-sample-annotations')).toHaveAttribute(
            'data-output-width',
            '240'
        );
        expect(screen.getByTestId('mock-sample-annotations')).toHaveAttribute(
            'data-output-height',
            '160'
        );
        expect(screen.getByTestId('mock-sample-annotations')).toHaveAttribute(
            'data-object-fit',
            'cover'
        );
    });

    it('renders no chips without tile fields', () => {
        render(SampleImageGridItem, {
            props: {
                sample: {
                    sample_id: 'image-1',
                    annotations: [],
                    tags: [{ tag_id: 't1', name: 'checked' }]
                } as unknown as ImageView,
                tileWidth: 240,
                tileHeight: 160,
                tileFields: []
            }
        });
        expect(screen.queryByTestId('tile-field-chips')).not.toBeInTheDocument();
    });

    it('renders a chip for each ticked tag', () => {
        render(SampleImageGridItem, {
            props: {
                sample: {
                    sample_id: 'image-1',
                    annotations: [],
                    tags: [{ tag_id: 't1', name: 'checked' }]
                } as unknown as ImageView,
                tileWidth: 240,
                tileHeight: 160,
                tileFields: ['tags']
            }
        });
        expect(
            within(screen.getByTestId('tile-field-chips')).getByText('checked')
        ).toBeInTheDocument();
    });

    it('colors the border of a source chip with the custom source color', () => {
        useAnnotationCollectionsFilter().setCollectionIdToName({ gt: 'Ground truth' });
        useCustomSourceColors().setCustomColor('Ground truth', '#445566');
        render(SampleImageGridItem, {
            props: {
                sample: {
                    sample_id: 'image-1',
                    annotations: [
                        {
                            annotation_type: 'object_detection',
                            annotation_collection_id: 'gt',
                            annotation_label: { annotation_label_name: 'car' }
                        }
                    ],
                    tags: []
                } as unknown as ImageView,
                tileWidth: 240,
                tileHeight: 160,
                tileFields: ['source:gt']
            }
        });
        const [chip] = screen.getAllByTestId('tile-field-chip');
        expect(chip).toHaveStyle({ 'border-color': '#445566' });
    });
});
