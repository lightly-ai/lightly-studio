import { usePostHog } from '#lib/hooks/index.ts';
import type {
    useStrategyBuilder,
    StrategyInstance,
    StrategyType
} from '#lib/hooks/useStrategyBuilder/index.ts';
import { get } from 'svelte/store';

type StrategyIdentity = Pick<StrategyInstance, 'id' | 'type'>;

interface UseStrategyActionsParams {
    collection: () => string;
    builder: () => ReturnType<typeof useStrategyBuilder>;
}

interface UseStrategyActionsReturn {
    menuOpen: () => void;
    add: (type: StrategyType) => void;
    duplicate: (strategy: StrategyIdentity) => void;
    remove: (strategy: StrategyIdentity) => void;
}

export function useStrategyActions({
    collection,
    builder
}: UseStrategyActionsParams): UseStrategyActionsReturn {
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
    function duplicate({ id, type }: StrategyIdentity) {
        builder().duplicateStrategy(id);
        trackEvent('sampling_strategy_duplicated', { ...properties(), strategy_type: type });
    }
    function remove({ id, type }: StrategyIdentity) {
        builder().removeStrategy(id);
        trackEvent('sampling_strategy_removed', { ...properties(), strategy_type: type });
    }
    return { menuOpen, add, duplicate, remove };
}
