import { render } from '@testing-library/svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { CreateQueryOptions, CreateQueryResult } from '@tanstack/svelte-query';
import * as tanstackQuery from '@tanstack/svelte-query';
import { getLabelingModelsOptions } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import type { LabelingModelsView } from '#lib/api/lightly_studio_local/index.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import { useLabelingModels } from './useLabelingModels.svelte';

const { getLabelingModels } = vi.hoisted(() => ({ getLabelingModels: vi.fn() }));
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    getLabelingModels
}));

const POLL_INTERVAL_MS = 5_000;

describe('useLabelingModels', () => {
    const model = { id: 'ltdetrv2-s-coco', task: 'object_detection', class_names: ['cat'] };
    const queryResult = {
        data: { models: [model], has_loading_models: false }
    } as unknown as CreateQueryResult<LabelingModelsView, Error>;

    beforeEach(() => {
        vi.resetAllMocks();
    });

    afterEach(() => {
        vi.useRealTimers();
        vi.restoreAllMocks();
    });

    it('asks again until the models are loaded', async () => {
        vi.useFakeTimers();
        getLabelingModels
            .mockResolvedValueOnce({ data: { models: [], has_loading_models: true } })
            .mockResolvedValue({ data: { models: [model], has_loading_models: false } });
        let labelingModels!: ReturnType<typeof useLabelingModels>;
        render(QueryHarness, {
            props: {
                setup: () => {
                    labelingModels = useLabelingModels(() => ({
                        collectionId: 'collection-1',
                        enabled: true
                    }));
                }
            }
        });

        await vi.advanceTimersByTimeAsync(0);
        expect(labelingModels.isAvailable).toBe(false);

        await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS);
        expect(labelingModels.models).toEqual([model]);
        expect(labelingModels.isAvailable).toBe(true);

        await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS * 2);
        expect(getLabelingModels).toHaveBeenCalledTimes(2);
    });

    it('queries the models and returns them', () => {
        const createQuerySpy = vi.spyOn(tanstackQuery, 'createQuery').mockReturnValue(queryResult);

        const labelingModels = useLabelingModels(() => ({
            collectionId: 'collection-1',
            enabled: true
        }));

        const options = createQuerySpy.mock.calls[0][0]() as CreateQueryOptions;
        expect(options.queryKey).toEqual(
            getLabelingModelsOptions({ query: { collection_id: 'collection-1' } }).queryKey
        );
        expect(options.enabled).toBe(true);
        expect(labelingModels.models).toEqual([model]);
        expect(labelingModels.isAvailable).toBe(true);
    });

    it('disables the query when enabled is false', () => {
        const createQuerySpy = vi.spyOn(tanstackQuery, 'createQuery').mockReturnValue(queryResult);

        useLabelingModels(() => ({ collectionId: 'collection-1', enabled: false }));

        const options = createQuerySpy.mock.calls[0][0]() as CreateQueryOptions;
        expect(options.enabled).toBe(false);
    });

    it('is not available without a ready model', () => {
        vi.spyOn(tanstackQuery, 'createQuery').mockReturnValue({
            data: { models: [], has_loading_models: false }
        } as unknown as CreateQueryResult<LabelingModelsView, Error>);

        const labelingModels = useLabelingModels(() => ({
            collectionId: 'collection-1',
            enabled: true
        }));

        expect(labelingModels.isAvailable).toBe(false);
    });
});
