import { describe, expect, it } from 'vitest';
import { withRequestQuery } from './withRequestQuery';

describe('withRequestQuery', () => {
    it('adds the query to the options', () => {
        expect(withRequestQuery({ path: 'p' }, { extra: 'x' })).toEqual({
            path: 'p',
            query: { extra: 'x' }
        });
    });

    it('leaves the options without a query key when there is no query', () => {
        expect(withRequestQuery({ path: 'p' }, undefined)).not.toHaveProperty('query');
    });
});
