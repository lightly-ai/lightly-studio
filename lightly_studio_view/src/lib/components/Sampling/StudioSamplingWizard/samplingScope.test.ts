import { samplingScope } from './samplingScope';

it('waits for the correct collection and classifier candidates', () => {
    const params = { collection_id: 'c', mode: 'classifier' as const };
    expect(samplingScope('other', params)).toBeNull();
    expect(samplingScope('c', params)).toBeNull();
    expect(
        samplingScope('c', {
            ...params,
            classifierSamples: { positiveSampleIds: [], negativeSampleIds: [] }
        })
    ).toBeNull();
});

it('restricts a classifier view to both sets of candidate IDs', () => {
    const scope = samplingScope('c', {
        collection_id: 'c',
        mode: 'classifier',
        classifierSamples: { positiveSampleIds: ['p'], negativeSampleIds: ['n'] }
    });
    expect(scope?.filter).toMatchObject({
        filter_type: 'image',
        sample_filter: { sample_ids: ['p', 'n'] }
    });
    expect(scope?.similarity_search).toBe(false);
});
