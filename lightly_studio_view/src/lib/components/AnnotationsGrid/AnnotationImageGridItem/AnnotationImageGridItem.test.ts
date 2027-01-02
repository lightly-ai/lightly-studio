import { render, screen } from '@testing-library/svelte';
import { describe, expect, it, vi } from 'vitest';
import '@testing-library/jest-dom';
import type { AnnotationView, ImageAnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import AnnotationImageGridItem from './AnnotationImageGridItem.svelte';

vi.mock('#lib/components/index.ts', async () => {
    const module = await import('../AnnotationItem/AnnotationCanvasMock.test.svelte');
    return { AnnotationCanvas: module.default };
});

vi.mock('#lib/hooks/useSettings.ts', async () => {
    const { writable } = await import('svelte/store');
    return {
        useSettings: () => ({
            gridViewThumbnailQualityStore: writable('raw'),
            settingsStore: writable({})
        })
    };
});

function buildAnnotation(orderValue?: number | null): AnnotationView {
    return {
        sample_id: 'ann-1',
        annotation_type: 'object_detection',
        annotation_label: { annotation_label_name: 'cat' },
        object_detection_details: { x: 10, y: 20, width: 100, height: 50 },
        order_value: orderValue
    } as unknown as AnnotationView;
}

const defaultProps = {
    image: {
        sample_id: 'img-1',
        width: 800,
        height: 600,
        sample: { collection_id: 'col-1' }
    } as unknown as ImageAnnotationView,
    containerWidth: 200,
    containerHeight: 150,
    cachedCollectionVersion: 'v1',
    showLabel: false
};

describe('AnnotationImageGridItem', () => {
    it('shows the sort value badge when the annotation has an order value', () => {
        render(AnnotationImageGridItem, {
            props: { ...defaultProps, annotation: buildAnnotation(0.75) }
        });

        expect(screen.getByText('0.75')).toBeInTheDocument();
    });
});
