import { render, screen, within } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { writable } from 'svelte/store';
import type { ImageSortExpr } from '$lib/hooks/useImagesInfinite/types';
import type { ImageView } from '$lib/api/lightly_studio_local';
import { useAnnotationCollectionsFilter, useCustomSourceColors } from '$lib/hooks';
import type { TileFieldId } from '$lib/utils';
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

const groundTruthCar = {
    annotation_type: 'object_detection',
    annotation_collection_id: 'gt',
    annotation_label: { annotation_label_name: 'car' }
};
const groundTruthCat = {
    annotation_type: 'classification',
    annotation_collection_id: 'gt',
    annotation_label: { annotation_label_name: 'cat' }
};

const defaultProps = {
    sample: {
        sample_id: 'image-1',
        annotations: [groundTruthCar, groundTruthCat],
        tags: [{ tag_id: 't1', name: 'checked' }]
    } as unknown as ImageView,
    tileWidth: 240,
    tileHeight: 160,
    tileFields: [] as TileFieldId[]
};

describe('SampleImageGridItem', () => {
    beforeEach(() => {
        imageSortBy.set(null);
        useAnnotationCollectionsFilter().setCollectionIdToName({});
        useCustomSourceColors().reset();
    });

    it('marks missing evaluation results and leaves ordinary missing sort values blank', async () => {
        render(SampleImageGridItem, { props: defaultProps });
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
        render(SampleImageGridItem, { props: { ...defaultProps, objectFit: 'cover' } });

        const annotations = screen.getByTestId('mock-sample-annotations');
        expect(annotations).toHaveAttribute('data-output-width', '240');
        expect(annotations).toHaveAttribute('data-output-height', '160');
        expect(annotations).toHaveAttribute('data-object-fit', 'cover');
    });

    it('shows the filename it gets at the bottom of the tile', () => {
        render(SampleImageGridItem, {
            props: { ...defaultProps, displayTextOnImage: 'cat_01.jpg' }
        });

        expect(screen.getByText('cat_01.jpg')).toHaveAttribute('title', 'cat_01.jpg');
    });

    it('darkens the bottom of the tile behind a filename only', async () => {
        const { rerender } = render(SampleImageGridItem, { props: defaultProps });
        expect(screen.queryByTestId('filename-scrim')).not.toBeInTheDocument();

        await rerender({ ...defaultProps, displayTextOnImage: 'cat_01.jpg' });

        expect(screen.getByTestId('filename-scrim')).toBeInTheDocument();
    });

    it('draws no chips and no class label when no field is ticked', () => {
        render(SampleImageGridItem, { props: defaultProps });

        expect(screen.queryByTestId('tile-field-chips')).not.toBeInTheDocument();
        expect(screen.queryByText('cat')).not.toBeInTheDocument();
    });

    it('draws a chip for each ticked tag', () => {
        render(SampleImageGridItem, { props: { ...defaultProps, tileFields: ['tags'] } });

        expect(
            within(screen.getByTestId('tile-field-chips')).getByText('checked')
        ).toBeInTheDocument();
    });

    it('draws the classes of the classifications as chips', () => {
        render(SampleImageGridItem, {
            props: { ...defaultProps, tileFields: ['classifications'] }
        });

        expect(within(screen.getByTestId('tile-field-chips')).getByText('cat')).toBeInTheDocument();
    });

    it('colors the border of a source chip with the custom source color', () => {
        useAnnotationCollectionsFilter().setCollectionIdToName({ gt: 'Ground truth' });
        useCustomSourceColors().setCustomColor('Ground truth', '#445566');
        render(SampleImageGridItem, { props: { ...defaultProps, tileFields: ['source:gt'] } });

        const [chip] = screen.getAllByTestId('tile-field-chip');
        expect(chip).toHaveStyle({ 'border-color': '#445566' });
    });

    it('shows the workflow state badge of a batched image', () => {
        render(SampleImageGridItem, {
            props: {
                sample: {
                    sample_id: 'image-1',
                    annotations: [],
                    workflow: { project_id: 'p', batch_id: 'b', state: 'in_review' }
                } as unknown as ImageView,
                tileWidth: 240,
                tileHeight: 160,
                tileFields: []
            }
        });

        expect(screen.getByTestId('workflow-grid-state-badge')).toHaveTextContent('In review');
    });

    it('shows only the state dot on tiles too narrow for the label', () => {
        render(SampleImageGridItem, {
            props: {
                sample: {
                    sample_id: 'image-1',
                    annotations: [],
                    workflow: { project_id: 'p', batch_id: 'b', state: 'in_review' }
                } as unknown as ImageView,
                tileWidth: 100,
                tileHeight: 100,
                tileFields: []
            }
        });

        expect(screen.getByTestId('workflow-grid-state-badge')).toHaveAttribute(
            'aria-label',
            'In review'
        );
        expect(screen.queryByTestId('workflow-grid-state-label')).not.toBeInTheDocument();
    });

    it('shows no workflow state badge for an image that is not batched', () => {
        render(SampleImageGridItem, {
            props: {
                sample: {
                    sample_id: 'image-1',
                    annotations: [],
                    workflow: null
                } as unknown as ImageView,
                tileWidth: 240,
                tileHeight: 160,
                tileFields: []
            }
        });

        expect(screen.queryByTestId('workflow-grid-state-badge')).not.toBeInTheDocument();
    });
});
