import { describe, expect, it } from 'vitest';
import type { AnnotationView } from '$lib/api/lightly_studio_local';
import type { MaskEdit, MaskEdits } from '$lib/services/maskEditStore';
import { applyMaskEdits, listPendingMasks } from './applyMaskEdits';

const maskAnnotation = (sampleId: string): AnnotationView => ({
    sample_id: sampleId,
    parent_sample_id: 'sample-1',
    annotation_collection_id: 'source-1',
    annotation_type: 'segmentation_mask',
    annotation_label: { annotation_label_name: 'cat' },
    created_at: new Date(0),
    segmentation_details: { x: 0, y: 0, width: 1, height: 1, segmentation_mask: [0, 1, 3] }
});

const editedMask = (annotation: AnnotationView): MaskEdit => ({
    kind: 'mask',
    pixels: new Uint8Array([0, 1, 1, 0]),
    encoded: { rle: [1, 2, 1], boundingBox: { x: 0, y: 0, width: 2, height: 2 } },
    origin: { kind: 'existing', annotation }
});

const createdMask = (labelName: string, annotationSource: string | null): MaskEdit => ({
    kind: 'mask',
    pixels: new Uint8Array([1, 0, 0, 0]),
    encoded: { rle: [0, 1, 3], boundingBox: { x: 0, y: 0, width: 1, height: 1 } },
    origin: { kind: 'new', parentSampleId: 'sample-1', labelName, annotationSource }
});
const collectionIdToName = { 'source-1': 'Ground truth', 'source-2': 'Predictions' };

describe('applyMaskEdits', () => {
    it('shows the edited mask and its bounding box instead of the cached one', () => {
        const annotation = maskAnnotation('mask-1');
        const edits: MaskEdits = new Map([['mask-1', editedMask(annotation)]]);

        const [edited] = applyMaskEdits([annotation], edits);

        expect(edited).toEqual({
            ...annotation,
            segmentation_details: { x: 0, y: 0, width: 2, height: 2, segmentation_mask: [1, 2, 1] }
        });
    });

    it('hides an annotation the store deleted', () => {
        const annotations = [maskAnnotation('mask-1'), maskAnnotation('mask-2')];
        const edits: MaskEdits = new Map([['mask-1', { kind: 'deleted', origin: null }]]);

        expect(applyMaskEdits(annotations, edits)).toEqual([annotations[1]]);
    });

    it('never adds an annotation the store created', () => {
        const annotations = [maskAnnotation('mask-1')];
        const edits: MaskEdits = new Map([['placeholder-1', createdMask('dog', null)]]);

        expect(applyMaskEdits(annotations, edits)).toEqual(annotations);
    });

    it('returns the same objects when there are no edits', () => {
        const annotations = [maskAnnotation('mask-1'), maskAnnotation('mask-2')];
        const edits: MaskEdits = new Map([['mask-2', editedMask(annotations[1])]]);

        expect(applyMaskEdits(annotations, new Map())).toBe(annotations);
        expect(applyMaskEdits(annotations, edits)[0]).toBe(annotations[0]);
    });
});

describe('listPendingMasks', () => {
    it('lists an annotation the store created until the cache has it', () => {
        const edits: MaskEdits = new Map([['mask-new', createdMask('dog', 'Predictions')]]);

        expect(listPendingMasks([maskAnnotation('mask-1')], edits, collectionIdToName)).toEqual([
            { id: 'mask-new', labelName: 'dog', collectionId: 'source-2', rle: [0, 1, 3] }
        ]);
        expect(listPendingMasks([maskAnnotation('mask-new')], edits, collectionIdToName)).toEqual(
            []
        );
    });

    it('has no source for a created annotation whose source is not known', () => {
        const edits: MaskEdits = new Map([
            ['mask-default', createdMask('dog', null)],
            ['mask-unknown', createdMask('dog', 'New source')]
        ]);

        expect(
            listPendingMasks([], edits, collectionIdToName).map((mask) => mask.collectionId)
        ).toEqual([null, null]);
    });

    it('lists an annotation that an undo re-created with the class and source of the original', () => {
        const original = maskAnnotation('mask-1');
        const edits: MaskEdits = new Map([['mask-recreated', editedMask(original)]]);

        expect(listPendingMasks([], edits, collectionIdToName)).toEqual([
            { id: 'mask-recreated', labelName: 'cat', collectionId: 'source-1', rle: [1, 2, 1] }
        ]);
    });

    it('leaves out edited and deleted annotations of the cache', () => {
        const annotation = maskAnnotation('mask-1');
        const edits: MaskEdits = new Map<string, MaskEdit>([
            ['mask-1', editedMask(annotation)],
            ['mask-2', { kind: 'deleted', origin: null }]
        ]);

        expect(listPendingMasks([annotation], edits, collectionIdToName)).toEqual([]);
    });
});
