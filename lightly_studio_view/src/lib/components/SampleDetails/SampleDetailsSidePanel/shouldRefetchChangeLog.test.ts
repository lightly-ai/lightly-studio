import { describe, expect, it } from 'vitest';
import { shouldRefetchChangeLog, type ChangeLogTrigger } from './shouldRefetchChangeLog';

const ANNOTATIONS = [{ id: 'a' }];
const CAPTIONS = [{ id: 'c' }];
const BASE: ChangeLogTrigger = {
    sampleId: 's1',
    annotations: ANNOTATIONS,
    captions: CAPTIONS,
    tab: 'details'
};

describe('shouldRefetchChangeLog', () => {
    it('does not refetch on the first run, the query fetches on mount', () => {
        expect(shouldRefetchChangeLog(null, BASE)).toBe(false);
    });

    it('refetches when the annotations of the same sample change, on either tab', () => {
        expect(shouldRefetchChangeLog(BASE, { ...BASE, annotations: [{ id: 'b' }] })).toBe(true);
        const history = { ...BASE, tab: 'history' as const };
        expect(shouldRefetchChangeLog(history, { ...history, captions: [] })).toBe(true);
    });

    it('refetches when the History tab opens', () => {
        expect(shouldRefetchChangeLog(BASE, { ...BASE, tab: 'history' })).toBe(true);
    });

    it('does not refetch when the Details tab opens', () => {
        expect(shouldRefetchChangeLog({ ...BASE, tab: 'history' }, BASE)).toBe(false);
    });

    it('does not refetch on navigation, the new sample has its own query', () => {
        const next = { ...BASE, sampleId: 's2', annotations: [], captions: [] };
        expect(shouldRefetchChangeLog(BASE, next)).toBe(false);
    });
});
