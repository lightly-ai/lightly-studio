import { render, waitFor } from '@testing-library/svelte';
import { createStrategyInstance } from '#lib/hooks/useStrategyBuilder/index.ts';
import {
    props,
    countSamplingPreselection,
    sampleTags
} from './tests/StudioSamplingWizard.testHelpers';
import SamplingRequestHarness from './SamplingRequestHarness.test.svelte';

function setup(retained?: string) {
    const { client, viewParams } = props;
    return render(SamplingRequestHarness, { client, viewParams, retained }).component.current;
}

it('preserves the requested additions when a combination starts or stops deduplicating', async () => {
    countSamplingPreselection.mockResolvedValue({
        data: { retained: 2, available: 2, outside_filter: 0 }
    });
    const current = setup('keepers');
    const original = current().instances;
    const draft = [...original, createStrategyInstance('deduplication')];
    expect(current().draftProblem([])).toBeDefined();
    expect(current().draftProblem(draft)).toBeDefined();
    await waitFor(() => expect(current().draftProblem(draft)).toBeUndefined());
    current().editCount(1);
    current().applyCombination(draft);
    expect(current().field.count).toBe(3);
    expect(current().direct?.goal).toBe('custom');
    expect(current().request.body).toMatchObject({
        preselected_tag_id: 'keepers',
        n_samples_to_select: 1
    });
    current().applyCombination(original);
    expect(current().field.count).toBe(1);
    expect(current().request.body).toMatchObject({
        preselected_tag_id: 'keepers',
        n_samples_to_select: 1,
        expected_preselected_count: undefined,
        strategies: [{ strategy_name: 'diversity' }]
    });
    current().changeGoal('typical');
    expect(current().custom).toBeUndefined();
});

it('checks every distinct example tag before allowing a combination', async () => {
    countSamplingPreselection.mockImplementation(({ path }) =>
        Promise.resolve({
            data: {
                retained: path.tag_id === 'keepers' ? 1 : 0,
                available: 2,
                outside_filter: 0
            }
        })
    );
    const current = setup();
    const draft = ['keepers', 'reviewed', 'keepers'].map((tag) => {
        const strategy = createStrategyInstance('similarity');
        strategy.params.query_tag_id = tag;
        return strategy;
    });
    current().applyCombination(draft);
    await waitFor(() => expect(current().problem).toContain('example tag with embeddings'));
    const requestedIds = countSamplingPreselection.mock.calls.map(([{ path }]) => path.tag_id);
    expect(requestedIds.sort()).toEqual(['keepers', 'reviewed']);
    expect(current().request.body).toBeUndefined();
    sampleTags.set([]);
    expect(current().draftProblem(draft)).toBeDefined();
});
