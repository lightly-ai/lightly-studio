import { useStrategyBuilder } from '#lib/hooks/useStrategyBuilder/index.ts';
import { get } from 'svelte/store';
import { expect, it, vi } from 'vitest';
import { useStrategyActions } from '.';

const { trackEvent } = vi.hoisted(() => ({ trackEvent: vi.fn() }));
vi.mock('#lib/hooks/index.ts', async (importOriginal) => ({
    ...((await importOriginal()) as object),
    usePostHog: () => ({ trackEvent })
}));

it('tracks each strategy action once with the current strategy count', () => {
    const builder = useStrategyBuilder();
    const collectionId = 'collection-1';
    const actions = useStrategyActions({ collection: () => collectionId, builder: () => builder });

    actions.add('similarity');
    const [strategy] = get(builder.instances);
    actions.menuOpen();
    actions.duplicate(strategy);
    actions.remove(strategy);

    const properties = { collection_id: collectionId, strategy_type: 'similarity' };
    const countAfterDuplication = 2;
    expect(trackEvent.mock.calls).toEqual([
        ['sampling_strategy_added', { ...properties, strategy_count: 1 }],
        ['add_strategy_menu_opened', { collection_id: collectionId, current_strategy_count: 1 }],
        ['sampling_strategy_duplicated', { ...properties, strategy_count: countAfterDuplication }],
        ['sampling_strategy_removed', { ...properties, strategy_count: 1 }]
    ]);
});
