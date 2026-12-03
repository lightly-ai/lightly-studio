import * as tanstackQuery from '@tanstack/svelte-query';
import type { CreateQueryResult } from '@tanstack/svelte-query';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useEgoMotion } from './useEgoMotion.svelte';

type QueryOptions = { queryKey: unknown[]; enabled: boolean };

describe('useEgoMotion', () => {
    let getOptions: () => QueryOptions;

    beforeEach(() => {
        vi.restoreAllMocks();
        vi.spyOn(tanstackQuery, 'createQuery').mockImplementation((thunk) => {
            getOptions = thunk as unknown as () => QueryOptions;
            return {} as CreateQueryResult;
        });
    });

    const setup = (params: { datasetId: string; sequenceId: string; enabled: boolean }) => {
        useEgoMotion(() => params);
        return getOptions();
    };

    it('does not fetch while disabled', () => {
        expect(
            setup({ datasetId: 'dataset-1', sequenceId: 'sequence-1', enabled: false }).enabled
        ).toBe(false);
    });

    it('fetches the ego motion of the sequence when enabled', () => {
        const options = setup({ datasetId: 'dataset-1', sequenceId: 'sequence-1', enabled: true });

        expect(options.enabled).toBe(true);
        expect(options.queryKey).toEqual([
            expect.objectContaining({
                _id: 'getEgoMotion',
                path: { dataset_id: 'dataset-1', sequence_id: 'sequence-1' }
            })
        ]);
    });

    it.each([
        { datasetId: '', sequenceId: 'sequence-1' },
        { datasetId: 'dataset-1', sequenceId: '' }
    ])('does not fetch without both ids: %o', ({ datasetId, sequenceId }) => {
        expect(setup({ datasetId, sequenceId, enabled: true }).enabled).toBe(false);
    });
});
