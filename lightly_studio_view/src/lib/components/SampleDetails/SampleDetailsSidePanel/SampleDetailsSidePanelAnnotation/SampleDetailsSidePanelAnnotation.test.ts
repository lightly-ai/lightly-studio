import { fireEvent, render, screen, within } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { page } from '$app/state';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import SampleDetailsSidePanelAnnotation from './SampleDetailsSidePanelAnnotation.svelte';

vi.mock('#lib/hooks/useSaveAnnotationClassColor/useSaveAnnotationClassColor.svelte.ts', () => ({
    useSaveAnnotationClassColor: () => ({ saveClassColor: vi.fn().mockResolvedValue(undefined) })
}));

vi.mock('$app/state', async () => {
    const { writable } = await import('svelte/store');
    return {
        page: {
            params: { collection_id: 'images' },
            data: { globalStorage: { isEditingMode: writable(true) } }
        }
    };
});
vi.mock('#lib/hooks/useAnnotationLabels/useAnnotationLabels.ts', () => ({
    useAnnotationLabels: () => ({ data: [] })
}));
const mocks = vi.hoisted(() => ({
    useAnnotation: vi.fn(),
    refetch: vi.fn()
}));
vi.mock('#lib/hooks/useAnnotation/useAnnotation.ts', () => ({
    useAnnotation: mocks.useAnnotation
}));
vi.mock('#lib/hooks/useUpdateAnnotationsMutation/useUpdateAnnotationsMutation.ts', () => ({
    useUpdateAnnotationsMutation: () => ({ updateAnnotations: vi.fn() })
}));
// The copy control mounts in editing mode; keep its data hooks isolated from the API.
vi.mock('#lib/hooks/useAnnotationCollections/useAnnotationCollections.ts', () => ({
    useAnnotationCollections: () => ({ data: [], isSuccess: true })
}));
vi.mock('#lib/hooks/useCreateAnnotation/useCreateAnnotation.ts', () => ({
    useCreateAnnotation: () => ({ createAnnotation: vi.fn() })
}));
vi.mock('#lib/hooks/useDeleteAnnotation/useDeleteAnnotation.ts', () => ({
    useDeleteAnnotation: () => ({ deleteAnnotation: vi.fn() })
}));
const annotation: AnnotationView = {
    sample_id: 'annotation',
    parent_sample_id: 'image',
    annotation_collection_id: 'predictions',
    annotation_type: 'object_detection',
    annotation_label: { annotation_label_name: 'hole' },
    created_at: new Date()
};
const defaultProps = {
    annotation,
    isSelected: false,
    onClick: vi.fn(),
    onUpdate: vi.fn(),
    onToggleShowAnnotation: vi.fn(),
    onDeleteAnnotation: vi.fn()
};

describe('SampleDetailsSidePanelAnnotation', () => {
    beforeEach(() => {
        page.data.globalStorage.isEditingMode.set(false);
        mocks.refetch.mockReset();
        mocks.useAnnotation.mockReset().mockReturnValue({
            updateAnnotation: vi.fn().mockResolvedValue(undefined),
            refetch: mocks.refetch
        });
    });

    it('shows the annotation it gets without fetching it again', () => {
        render(SampleDetailsSidePanelAnnotation, defaultProps);

        expect(screen.getByLabelText('Select hole annotation')).toBeInTheDocument();
        const params = mocks.useAnnotation.mock.calls[0][0]();
        expect(params).toMatchObject({ annotationId: 'annotation', enabled: false });
    });

    it.each([false, true])('keeps confidence visible with editing=%s', async (editing) => {
        page.data.globalStorage.isEditingMode.set(editing);
        const props = { ...defaultProps, annotation: { ...annotation, confidence: 0.41 } };
        const { rerender } = render(SampleDetailsSidePanelAnnotation, props);
        expect(screen.getByText('Confidence: 0.41')).toBeInTheDocument();
        await rerender({ ...props, isHidden: true });
        expect(screen.getByText('Confidence: 0.41')).toBeInTheDocument();
        await rerender({ ...props, annotation: { ...annotation, confidence: 0 } });
        expect(screen.getByText('Confidence: 0')).toBeInTheDocument();
        await rerender({ ...props, annotation: { ...annotation, confidence: null } });
        expect(screen.queryByText(/Confidence:/)).not.toBeInTheDocument();
    });

    it('requests an unlock when the lock icon of a locked segmentation mask is clicked', async () => {
        page.data.globalStorage.isEditingMode.set(true);
        const onToggleLock = vi.fn();
        render(SampleDetailsSidePanelAnnotation, {
            ...defaultProps,
            annotation: { ...annotation, annotation_type: 'segmentation_mask' },
            isLocked: true,
            onToggleLock
        });

        const unlockButton = screen.getByRole('button', { name: 'Unlock hole annotation' });
        expect(unlockButton).toHaveAccessibleDescription(/^Unlock annotation\. Allows new brush/);

        await fireEvent.click(unlockButton);

        expect(onToggleLock).toHaveBeenCalledOnce();
    });

    it.each([false, true])('shows attribute values as text with editing=%s', async (editing) => {
        page.data.globalStorage.isEditingMode.set(editing);
        const onClick = vi.fn();
        render(SampleDetailsSidePanelAnnotation, {
            ...defaultProps,
            onClick,
            annotation: {
                ...annotation,
                attribute_values: [
                    {
                        attribute: { attribute_id: 'visibility-id', name: 'visibility' },
                        option: { attribute_option_id: 'fair-id', name: 'fair' },
                        source: 'inherited'
                    }
                ]
            }
        });

        const line = screen.getByTestId('attribute-value');
        expect(line).toHaveTextContent('visibility: fair from an earlier frame');
        expect(within(line).queryByRole('combobox')).not.toBeInTheDocument();
        await fireEvent.click(line);
        expect(onClick).toHaveBeenCalledOnce();
    });
});
