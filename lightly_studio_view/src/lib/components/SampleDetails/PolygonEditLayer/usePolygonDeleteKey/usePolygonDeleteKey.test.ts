import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import type { PolygonParts, PolygonSelection } from '#lib/utils/index.ts';
import { usePolygonDeleteKey } from './usePolygonDeleteKey';

const { labelContext, setAnnotationId, deleteWithUndo } = vi.hoisted(() => {
    const labelContext: {
        annotationId: string | null;
        isMovingAnnotation?: boolean;
        isOnAnnotationDetailsView?: boolean;
    } = {
        annotationId: null
    };
    return {
        labelContext,
        setAnnotationId: vi.fn((id: string | null) => {
            labelContext.annotationId = id;
        }),
        deleteWithUndo: vi.fn()
    };
});

vi.mock('#lib/contexts/SampleDetailsAnnotation.svelte.ts', () => ({
    useAnnotationLabelContext: () => ({ context: labelContext, setAnnotationId })
}));
vi.mock('#lib/hooks/useDeleteAnnotationWithUndo/useDeleteAnnotationWithUndo.svelte.ts', () => ({
    useDeleteAnnotationWithUndo: () => ({ deleteWithUndo })
}));

const SQUARE: PolygonParts[number] = [
    [10, 10],
    [30, 10],
    [30, 30],
    [10, 30]
];
const TRIANGLE: PolygonParts[number] = [
    [50, 50],
    [70, 50],
    [70, 70]
];
const ANNOTATION = { sample_id: 'polygon-1' } as AnnotationView;

const setUp = (selection: PolygonSelection, parts: PolygonParts = [SQUARE, TRIANGLE]) => {
    const params = {
        getAnnotation: () => ANNOTATION,
        getCollectionId: () => 'images',
        getParts: () => parts,
        getSelection: () => selection,
        save: vi.fn(),
        refetch: vi.fn(),
        select: vi.fn()
    };
    return { params, ...usePolygonDeleteKey(params) };
};

const flushPromises = () => new Promise((resolve) => setTimeout(resolve));
const keyDown = (key: string, options: KeyboardEventInit = {}) =>
    new KeyboardEvent('keydown', { key, ...options });

describe('usePolygonDeleteKey', () => {
    beforeEach(() => {
        labelContext.annotationId = 'polygon-1';
        labelContext.isMovingAnnotation = false;
        labelContext.isOnAnnotationDetailsView = false;
        setAnnotationId.mockClear();
        deleteWithUndo.mockReset();
        deleteWithUndo.mockResolvedValue(true);
    });

    it('Backspace on a selected part saves without it and selects the annotation level', () => {
        const { params, handleKeyDown } = setUp({ level: 'part', partIndex: 0 });

        expect(handleKeyDown(keyDown('Backspace'))).toBe(true);

        expect(params.save).toHaveBeenCalledWith({
            annotationId: 'polygon-1',
            previous: [SQUARE, TRIANGLE],
            next: [TRIANGLE],
            edit: 'delete_part'
        });
        expect(params.select).toHaveBeenCalledWith({ level: 'annotation' });
        expect(deleteWithUndo).not.toHaveBeenCalled();
    });

    it('Delete at the annotation level deletes the annotation and deselects it', async () => {
        const { params, handleKeyDown } = setUp({ level: 'annotation' });

        expect(handleKeyDown(keyDown('Delete'))).toBe(true);

        expect(deleteWithUndo).toHaveBeenCalledWith(ANNOTATION, params.refetch);
        expect(params.save).not.toHaveBeenCalled();
        await vi.waitFor(() => expect(labelContext.annotationId).toBeNull());
    });

    it('a delete keeps the selection of another annotation', async () => {
        labelContext.annotationId = 'other';
        const { handleKeyDown } = setUp({ level: 'annotation' });

        handleKeyDown(keyDown('Delete'));

        await flushPromises();
        expect(setAnnotationId).not.toHaveBeenCalled();
    });

    it('Delete during a drag is used but deletes nothing', () => {
        labelContext.isMovingAnnotation = true;
        const { params, handleKeyDown } = setUp({ level: 'annotation' });

        expect(handleKeyDown(keyDown('Delete'))).toBe(true);

        expect(params.save).not.toHaveBeenCalled();
        expect(deleteWithUndo).not.toHaveBeenCalled();
    });

    it('a repeated press and other keys are not used', () => {
        const { params, handleKeyDown } = setUp({ level: 'part', partIndex: 0 });

        expect(handleKeyDown(keyDown('Delete', { repeat: true }))).toBe(false);
        expect(handleKeyDown(keyDown('a'))).toBe(false);

        expect(params.save).not.toHaveBeenCalled();
        expect(deleteWithUndo).not.toHaveBeenCalled();
    });

    describe('on the annotation details page', () => {
        beforeEach(() => {
            labelContext.isOnAnnotationDetailsView = true;
        });

        it('leaves a delete that removes the annotation to the delete confirmation', () => {
            const annotationLevel = setUp({ level: 'annotation' });
            const loneVertex = setUp(
                { level: 'vertex', partIndex: 0, vertexIndex: 0, fromPart: false },
                [TRIANGLE]
            );

            expect(annotationLevel.handleKeyDown(keyDown('Delete'))).toBe(false);
            expect(loneVertex.handleKeyDown(keyDown('Delete'))).toBe(false);

            expect(annotationLevel.params.save).not.toHaveBeenCalled();
            expect(loneVertex.params.save).not.toHaveBeenCalled();
            expect(deleteWithUndo).not.toHaveBeenCalled();
        });

        it('still deletes a part of two', () => {
            const { params, handleKeyDown } = setUp({ level: 'part', partIndex: 0 });

            expect(handleKeyDown(keyDown('Delete'))).toBe(true);

            expect(params.save).toHaveBeenCalledWith(
                expect.objectContaining({ edit: 'delete_part' })
            );
        });

        it('swallows Delete during a drag', () => {
            labelContext.isMovingAnnotation = true;
            const { params, handleKeyDown } = setUp({ level: 'annotation' });

            expect(handleKeyDown(keyDown('Delete'))).toBe(true);

            expect(params.save).not.toHaveBeenCalled();
        });
    });
});
