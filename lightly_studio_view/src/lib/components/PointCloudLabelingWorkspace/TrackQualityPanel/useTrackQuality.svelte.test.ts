import * as tanstackQuery from '@tanstack/svelte-query';
import type { CreateQueryResult } from '@tanstack/svelte-query';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { getTrackQualitySequenceQueryKey } from '../FrameTimeline/invalidateSequenceTrackQueries';
import { useTrackQuality } from './useTrackQuality.svelte';

type QueryOptions = { queryKey: unknown[]; enabled: boolean };

describe('useTrackQuality', () => {
    let getOptions: () => QueryOptions;

    beforeEach(() => {
        vi.restoreAllMocks();
        vi.spyOn(tanstackQuery, 'createQuery').mockImplementation((thunk) => {
            getOptions = thunk as unknown as () => QueryOptions;
            return {} as CreateQueryResult;
        });
    });

    const setup = (params: { datasetId: string; sequenceId: string; enabled: boolean }) => {
        useTrackQuality(() => params);
        return getOptions();
    };

    it('does not fetch while disabled', () => {
        expect(
            setup({ datasetId: 'dataset-1', sequenceId: 'sequence-1', enabled: false }).enabled
        ).toBe(false);
    });

    it('fetches the track quality of the sequence when enabled', () => {
        const options = setup({ datasetId: 'dataset-1', sequenceId: 'sequence-1', enabled: true });

        expect(options.enabled).toBe(true);
        expect(options.queryKey).toEqual([
            expect.objectContaining(
                getTrackQualitySequenceQueryKey({
                    datasetId: 'dataset-1',
                    sequenceId: 'sequence-1'
                })[0]
            )
        ]);
    });

    it.each([
        { datasetId: '', sequenceId: 'sequence-1' },
        { datasetId: 'dataset-1', sequenceId: '' }
    ])('does not fetch without both ids: %o', ({ datasetId, sequenceId }) => {
        expect(setup({ datasetId, sequenceId, enabled: true }).enabled).toBe(false);
    });
});
