import { describe, expect, it } from 'vitest';
import { withNamedFilter } from './withNamedFilter';

describe('withNamedFilter', () => {
    it.each([undefined, null])('starts from %s', (namedFilters) => {
        expect(withNamedFilter(namedFilters, 'parity', ['even'])).toEqual({ parity: ['even'] });
    });

    it('replaces the values of one name without mutating the input', () => {
        const namedFilters = { parity: ['even'], size: ['small'] };

        expect(withNamedFilter(namedFilters, 'parity', ['odd'])).toEqual({
            parity: ['odd'],
            size: ['small']
        });
        expect(namedFilters).toEqual({ parity: ['even'], size: ['small'] });
    });

    it('removes a name with an empty list without mutating the input', () => {
        const namedFilters = { parity: ['even'], size: ['small'] };

        expect(withNamedFilter(namedFilters, 'parity', [])).toEqual({ size: ['small'] });
        expect(namedFilters).toEqual({ parity: ['even'], size: ['small'] });
    });

    it('returns undefined when no names are left', () => {
        expect(withNamedFilter({ parity: ['even'] }, 'parity', [])).toBeUndefined();
        expect(withNamedFilter(undefined, 'parity', [])).toBeUndefined();
    });
});
