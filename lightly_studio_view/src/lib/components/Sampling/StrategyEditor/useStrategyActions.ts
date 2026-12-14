import { usePostHog } from '$lib/hooks';
import type {
    useStrategyBuilder,
    StrategyInstance,
    StrategyType
} from '$lib/hooks/useStrategyBuilder';
import { get } from 'svelte/store';

export function useStrategyActions(
    collection: () => string,
    builder: () => ReturnType<typeof useStrategyBuilder>
) {
    const { trackEvent } = usePostHog();
    function properties() {
        return { collection_id: collection(), strategy_count: get(builder().instances).length };
    }
    function menuOpen() {
        trackEvent('add_strategy_menu_opened', {
            collection_id: collection(),
            current_strategy_count: get(builder().instances).length
        });
    }
    function add(type: StrategyType) {
        builder().addStrategy(type);
        trackEvent('sampling_strategy_added', { ...properties(), strategy_type: type });
    }
    function duplicate({ id, type }: StrategyInstance) {
        builder().duplicateStrategy(id);
        trackEvent('sampling_strategy_duplicated', { ...properties(), strategy_type: type });
    }
    function remove({ id, type }: StrategyInstance) {
        builder().removeStrategy(id);
        trackEvent('sampling_strategy_removed', { ...properties(), strategy_type: type });
    }
    return { menuOpen, add, duplicate, remove };
}
