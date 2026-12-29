import { fireEvent, render, screen } from '@testing-library/svelte';
import { flushSync } from 'svelte';
import { describe, expect, it, vi } from 'vitest';
import type { ComponentProps } from 'svelte';
import {
    COLLECTION_ID,
    PREVIEW,
    renderAssistedLabeling,
    SAMPLE_ID
} from '#lib/components/SampleDetails/AssistedLabelingPopUps/assistedLabeling.testHelpers.ts';
import AssistedLabelingOverlays from './AssistedLabelingOverlays.svelte';

type AssistedLabeling = ComponentProps<typeof AssistedLabelingOverlays>['assistedLabeling'];

const setup = (activeTool: string | null) =>
    render(AssistedLabelingOverlays, {
        props: {
            sample: { sampleId: 'sample-1', width: 100, height: 100 },
            visibleAnnotations: [],
            scale: 1,
            // Only the fields the overlays read.
            assistedLabeling: {
                activeTool,
                isPanning: false,
                state: { saveAs: 'box', isDrawingInstancesBox: true },
                instances: { predictions: [], boxes: [], isSaving: false },
                endInstancesBoxDrawing: vi.fn()
            } as unknown as AssistedLabeling
        }
    });

const INTERACTIVE_PATH = '/api/annotate/interactive';
const sampleIds = { collection_id: COLLECTION_ID, sample_id: SAMPLE_ID };

describe('AssistedLabelingOverlays', () => {
    it('renders the overlay of the active tool only', () => {
        expect(
            setup('find-instances').container.querySelector('rect[role="button"]')
        ).not.toBeNull();
        expect(setup(null).container.querySelector('rect[role="button"]')).toBeNull();
    });

    it('selects an object with clicks, then saves it with Enter', async () => {
        const { getImage, clickImage, getRequestBodies, getSavedAnnotations } =
            renderAssistedLabeling({
                tool: 'smart-select'
            });

        await clickImage({ x: 20, y: 40 });
        await clickImage({ x: 80, y: 60, shiftKey: true });

        const positivePoint = { x: 0.2, y: 0.4, positive: true };
        const negativePoint = { x: 0.8, y: 0.6, positive: false };
        await vi.waitFor(() =>
            expect(getRequestBodies(INTERACTIVE_PATH)).toEqual([
                { ...sampleIds, points: [positivePoint] },
                { ...sampleIds, points: [positivePoint, negativePoint] }
            ])
        );
        expect(screen.getByTestId('smart-select-positive-point')).toBeInTheDocument();
        expect(screen.getByTestId('smart-select-negative-point')).toBeInTheDocument();

        await screen.findByTestId('annotation-preview');
        await fireEvent.keyDown(getImage(), { key: 'Enter' });

        await vi.waitFor(() =>
            expect(getSavedAnnotations()).toEqual([
                {
                    parent_sample_id: SAMPLE_ID,
                    annotation_label_id: 'label-object',
                    annotation_type: 'segmentation_mask',
                    segmentation_mask: PREVIEW.segmentation_mask,
                    ...PREVIEW.bbox
                }
            ])
        );
    });

    it('selects an object with a drag and keeps the preview during a pan', async () => {
        const { harness, getImage, dragOnImage, getRequestBodies } = renderAssistedLabeling({
            tool: 'smart-select'
        });

        await dragOnImage({ x: 50, y: 75 }, { x: 25, y: 25 });

        await screen.findByTestId('annotation-preview');
        expect(getRequestBodies(INTERACTIVE_PATH)).toEqual([
            { ...sampleIds, boxes: [{ x: 0.25, y: 0.25, width: 0.25, height: 0.5 }] }
        ]);
        expect(screen.queryByTestId('smart-select-positive-point')).not.toBeInTheDocument();

        harness.startPan();
        flushSync();
        expect(getImage()).toHaveAttribute('pointer-events', 'none');
        expect(screen.getByTestId('annotation-preview')).toBeInTheDocument();
    });

    it('clears the selected object with Escape', async () => {
        const { getImage, clickImage } = renderAssistedLabeling({ tool: 'smart-select' });
        await clickImage({ x: 20, y: 40 });
        await screen.findByTestId('annotation-preview');

        await fireEvent.keyDown(getImage(), { key: 'Escape' });

        expect(screen.queryByTestId('annotation-preview')).not.toBeInTheDocument();
        expect(screen.queryByTestId('smart-select-positive-point')).not.toBeInTheDocument();
        expect(screen.getByRole('dialog', { name: 'Select object' })).toBeInTheDocument();
    });

    it('deletes model suggestions by mouse and keyboard, then runs again', async () => {
        renderAssistedLabeling({ tool: 'label-with-model' });
        await fireEvent.click(screen.getByRole('button', { name: 'Run model' }));
        expect(await screen.findByText('cat 90%')).toBeInTheDocument();
        expect(screen.getByText('dog 60%')).toBeInTheDocument();

        await fireEvent.click(
            screen.getByRole('button', { name: 'Delete suggested annotation 1' })
        );
        expect(screen.queryByText('cat 90%')).not.toBeInTheDocument();
        expect(screen.getByText('1 suggested annotation')).toBeInTheDocument();

        await fireEvent.click(screen.getByRole('button', { name: 'Run again' }));
        expect(await screen.findByText('cat 90%')).toBeInTheDocument();

        for (const className of ['cat 90%', 'dog 60%']) {
            await fireEvent.keyDown(
                screen.getByRole('button', { name: 'Delete suggested annotation 1' }),
                { key: ' ' }
            );
            expect(screen.queryByText(className)).not.toBeInTheDocument();
        }
        expect(screen.getByRole('button', { name: 'Run model' })).toBeInTheDocument();
    });
});
