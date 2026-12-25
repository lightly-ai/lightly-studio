import { describe, expect, it } from 'vitest';
import { APP_ROUTES } from '#lib/routes.ts';
import { gridTypeOfRoute } from './gridTypeOfRoute';

describe('gridTypeOfRoute', () => {
    it('maps each collection grid route to its grid type', () => {
        expect(gridTypeOfRoute(APP_ROUTES.annotations)).toBe('annotations');
        expect(gridTypeOfRoute(APP_ROUTES.images)).toBe('images');
        expect(gridTypeOfRoute(APP_ROUTES.captions)).toBe('captions');
        expect(gridTypeOfRoute(APP_ROUTES.frames)).toBe('video_frames');
        expect(gridTypeOfRoute(APP_ROUTES.videos)).toBe('videos');
        expect(gridTypeOfRoute(APP_ROUTES.groups)).toBe('groups');
        expect(gridTypeOfRoute(APP_ROUTES.mcapSequences)).toBe('mcap_sequences');
    });

    it('returns null for a route without a grid', () => {
        expect(gridTypeOfRoute(APP_ROUTES.pointCloudLabeling)).toBeNull();
        expect(gridTypeOfRoute(null)).toBeNull();
    });
});
