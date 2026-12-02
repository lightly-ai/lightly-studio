import { describe, expect, it } from 'vitest';
import { isAssistedLabelingView } from './isAssistedLabelingView';

describe('isAssistedLabelingView', () => {
    it('is true on the sample details view', () => {
        expect(isAssistedLabelingView({ isOnAnnotationDetailsView: false })).toBe(true);
    });

    it('is false on the annotation details view', () => {
        expect(isAssistedLabelingView({ isOnAnnotationDetailsView: true })).toBe(false);
    });
});
