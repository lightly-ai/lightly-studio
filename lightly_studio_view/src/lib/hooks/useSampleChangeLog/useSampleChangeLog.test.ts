import { describe, expect, it, vi } from 'vitest';
import { createQuery } from '@tanstack/svelte-query';
import { useSampleChangeLog } from './useSampleChangeLog';

vi.mock('@tanstack/svelte-query', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@tanstack/svelte-query')>()),
    createQuery: vi.fn(() => ({}))
}));

describe('useSampleChangeLog', () => {
    it('queries the change log of the given sample', () => {
        useSampleChangeLog(() => ({ sampleId: 's1' }));

        const getOptions = vi.mocked(createQuery).mock.calls[0][0] as () => {
            queryKey: Array<{ _id: string; path: { sample_id: string } }>;
        };
        const [key] = getOptions().queryKey;
        expect(key._id).toBe('getSampleChangeLog');
        expect(key.path).toEqual({ sample_id: 's1' });
    });
});
