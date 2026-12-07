import { describe, expect, it } from 'vitest';
import {
    buildLabeler,
    createDefaultValues,
    describeModel,
    parseNames,
    SAM3_CHOICE
} from './autoLabelForm';

describe('parseNames', () => {
    it('trims names and drops empty and repeated names', () => {
        expect(parseNames(' car, person,, car ,')).toEqual(['car', 'person']);
    });
});

describe('createDefaultValues', () => {
    it('names the annotation source after the model', () => {
        expect(createDefaultValues('detector', []).annotationSource).toBe('detector');
        expect(createDefaultValues(SAM3_CHOICE, ['car']).annotationSource).toBe('sam3');
        expect(createDefaultValues(SAM3_CHOICE, ['car', 'person']).prompts).toBe('car, person');
    });
});

describe('buildLabeler', () => {
    it('builds a SAM3 labeler from the prompts', () => {
        const values = {
            ...createDefaultValues(SAM3_CHOICE, []),
            prompts: 'car, person',
            maxInstances: 4,
            boxesOnly: true
        };

        expect(buildLabeler(values)).toEqual({
            kind: 'sam3',
            prompts: ['car', 'person'],
            threshold: 0.5,
            max_instances: 4,
            boxes_only: true
        });
    });

    it('returns null for SAM3 without prompts', () => {
        expect(
            buildLabeler({ ...createDefaultValues(SAM3_CHOICE, []), prompts: ' , ' })
        ).toBeNull();
    });

    it('builds a model labeler that keeps all classes by default', () => {
        expect(buildLabeler(createDefaultValues('detector', []))).toEqual({
            kind: 'model',
            model_id: 'detector',
            threshold: 0.5,
            class_names: null
        });
        expect(
            buildLabeler({ ...createDefaultValues('detector', []), classNames: 'cat' })
        ).toMatchObject({ class_names: ['cat'] });
    });

    it('returns null without a model', () => {
        expect(buildLabeler(createDefaultValues('', []))).toBeNull();
    });
});

describe('describeModel', () => {
    it('shows the ID, the task and the number of classes', () => {
        expect(
            describeModel({ id: 'seg', task: 'instance_segmentation', class_names: ['cat'] })
        ).toBe('seg · instance segmentation · 1 class');
    });
});
