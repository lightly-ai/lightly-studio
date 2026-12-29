import { fireEvent, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { flushSync } from 'svelte';
import { describe, expect, it, vi } from 'vitest';
import {
    COLLECTION_ID,
    PREVIEW,
    renderAssistedLabeling,
    SAMPLE_ID
} from './assistedLabeling.testHelpers';

const pickClass = async (user: ReturnType<typeof userEvent.setup>, className: string) => {
    await user.click(screen.getByRole('combobox', { name: /^Annotation class/ }));
    await user.click(await screen.findByRole('option', { name: className }));
};

describe('AssistedLabelingPopUps', () => {
    it.each([
        { tool: 'smart-select', title: 'Select object' },
        { tool: 'find-instances', title: 'Find objects' },
        { tool: 'label-with-model', title: 'Auto-label' }
    ] as const)('shows only the $title pop-up and hides it during a pan', ({ tool, title }) => {
        const { harness } = renderAssistedLabeling({ tool });
        expect(screen.getAllByRole('dialog')).toEqual([
            screen.getByRole('dialog', { name: title })
        ]);

        harness.startPan();
        flushSync();
        expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

        harness.endPan();
        flushSync();
        expect(screen.getByRole('dialog', { name: title })).toBeInTheDocument();
    });

    it('saves a selected object with the class and the output type of the pop-up', async () => {
        const user = userEvent.setup();
        const { clickImage, getSavedAnnotations, refetch } = renderAssistedLabeling({
            tool: 'smart-select'
        });

        await pickClass(user, 'dog');
        await user.click(screen.getByRole('button', { name: 'Save as Bounding box' }));
        await clickImage({ x: 20, y: 40 });
        await vi.waitFor(() =>
            expect(screen.getByRole('button', { name: 'Save box' })).toBeEnabled()
        );
        await user.click(screen.getByRole('button', { name: 'Save box' }));

        await vi.waitFor(() => expect(refetch).toHaveBeenCalledOnce());
        expect(getSavedAnnotations()).toEqual([
            {
                parent_sample_id: SAMPLE_ID,
                annotation_label_id: 'label-dog',
                annotation_type: 'object_detection',
                ...PREVIEW.bbox
            }
        ]);
        expect(screen.queryByTestId('annotation-preview')).not.toBeInTheDocument();
    });

    it('finds objects with the prompt and an example box, then saves them', async () => {
        const user = userEvent.setup();
        const { dragOnImage, getRequestBodies, getSavedAnnotations } = renderAssistedLabeling({
            tool: 'find-instances'
        });

        await user.click(screen.getByRole('button', { name: 'Add example box' }));
        await dragOnImage({ x: 10, y: 20 }, { x: 60, y: 70 });
        await user.type(screen.getByLabelText('What do you want to find?'), 'cats');
        await user.click(screen.getByRole('button', { name: 'Find' }));

        await screen.findByText('Choose an annotation class to save.');
        expect(getRequestBodies('/api/annotate/instances')).toEqual([
            {
                collection_id: COLLECTION_ID,
                sample_id: SAMPLE_ID,
                text_prompt: 'cats',
                boxes: [{ x: 0.1, y: 0.2, width: 0.5, height: expect.closeTo(0.5) }]
            }
        ]);

        await pickClass(user, 'cat');
        await user.click(screen.getByRole('button', { name: 'Save as Bounding box' }));
        await user.click(screen.getByRole('button', { name: 'Save box' }));

        // A save clears the prompt for the next search.
        await vi.waitFor(() =>
            expect(screen.getByLabelText('What do you want to find?')).toHaveValue('')
        );
        expect(getSavedAnnotations()).toEqual([
            expect.objectContaining({
                annotation_label_id: 'label-cat',
                annotation_type: 'object_detection'
            })
        ]);
    });

    it('runs the picked model with the picked confidence and saves boxes', async () => {
        const user = userEvent.setup();
        const { getRequestBodies, getSavedAnnotations } = renderAssistedLabeling({
            tool: 'label-with-model'
        });

        await user.click(screen.getByTestId('label-with-model-select'));
        await user.click(await screen.findByRole('option', { name: 'segmenter' }));
        await fireEvent.keyDown(screen.getByRole('slider', { name: 'Minimum confidence' }), {
            key: 'ArrowRight'
        });
        expect(screen.getByText('0.55')).toBeInTheDocument();
        await user.click(screen.getByRole('button', { name: 'Run model' }));

        await screen.findByText('2 suggested annotations');
        expect(getRequestBodies('/api/annotate/models/predict')).toEqual([
            {
                collection_id: COLLECTION_ID,
                sample_id: SAMPLE_ID,
                model_id: 'segmenter',
                threshold: 0.55
            }
        ]);

        await user.click(screen.getByRole('button', { name: 'Save as Bounding box' }));
        await user.click(screen.getByRole('button', { name: 'Save 2' }));

        expect(await screen.findByRole('button', { name: 'Run model' })).toBeEnabled();
        expect(getSavedAnnotations()).toEqual(
            ['label-cat', 'label-dog'].map((labelId) =>
                expect.objectContaining({
                    annotation_label_id: labelId,
                    annotation_type: 'object_detection'
                })
            )
        );
    });
});
