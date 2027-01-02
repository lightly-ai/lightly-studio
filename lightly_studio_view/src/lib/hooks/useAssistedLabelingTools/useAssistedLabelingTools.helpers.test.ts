import { describe, expect, it } from 'vitest';
import type { LabelingModelView } from '#lib/api/lightly_studio_local/index.ts';
import {
    findSelectedModel,
    getModelSaveAs,
    toAssistedLabelingTool
} from './useAssistedLabelingTools.helpers';

const detector: LabelingModelView = { id: 'detector', task: 'object_detection', class_names: [] };
const segmenter: LabelingModelView = {
    id: 'segmenter',
    task: 'instance_segmentation',
    class_names: []
};

describe('toAssistedLabelingTool', () => {
    it('returns an assisted labeling tool and null for other tools', () => {
        expect(toAssistedLabelingTool('find-instances')).toBe('find-instances');
        expect(toAssistedLabelingTool('brush')).toBeNull();
        expect(toAssistedLabelingTool(undefined)).toBeNull();
    });
});

describe('findSelectedModel', () => {
    it('returns the model with the id', () => {
        expect(findSelectedModel([detector, segmenter], 'segmenter')).toBe(segmenter);
    });

    it('falls back to the first model for a null or unknown id', () => {
        expect(findSelectedModel([detector, segmenter], null)).toBe(detector);
        expect(findSelectedModel([detector, segmenter], 'missing')).toBe(detector);
    });

    it('returns null without models', () => {
        expect(findSelectedModel([], null)).toBeNull();
    });
});

describe('getModelSaveAs', () => {
    it('keeps the choice for instance segmentation models', () => {
        expect(getModelSaveAs(segmenter, 'mask')).toBe('mask');
    });

    it('saves boxes for detection models and without a model', () => {
        expect(getModelSaveAs(detector, 'mask')).toBe('box');
        expect(getModelSaveAs(null, 'mask')).toBe('box');
    });
});
