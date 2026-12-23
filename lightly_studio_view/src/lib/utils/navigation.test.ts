import { afterEach, describe, expect, it } from 'vitest';
import { redirectTo } from './navigation';

describe('redirectTo', () => {
    afterEach(() => {
        window.location.hash = '';
    });

    it('navigates to the given URL', () => {
        // jsdom implements only hash navigation.
        redirectTo('#target');

        expect(window.location.hash).toBe('#target');
    });
});
