import { describe, expect, it } from 'vitest';
import { routeHelpers } from '#lib/routes.ts';
import type { PageLoadEvent } from './$types';
import { load } from './+page';

describe('[collection_type]/+page.ts', () => {
    it('redirects an incomplete URL to the home page', async () => {
        await expect(load({} as PageLoadEvent)).rejects.toMatchObject({
            status: 307,
            location: routeHelpers.toHome()
        });
    });
});
