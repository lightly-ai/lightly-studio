import { get } from 'svelte/store';
import { useGlobalStorage, usePostHog } from '#lib/hooks/index.ts';

type PanelType = Parameters<ReturnType<typeof useGlobalStorage>['setActivePanel']>[0];

interface UseSidePanelTabsParams {
    getCollectionId: () => string;
}

export function useSidePanelTabs({ getCollectionId }: UseSidePanelTabsParams) {
    const { activePanel, setActivePanel } = useGlobalStorage();
    const { trackEvent } = usePostHog();

    function open(panel: PanelType, trigger: 'tab' | 'menu' | 'tag_menu') {
        if (get(activePanel) === panel) return;
        setActivePanel(panel);
        trackEvent('tool_panel_opened', {
            collection_id: getCollectionId(),
            panel_type: panel,
            trigger
        });
    }

    function toggle(current: PanelType, panel: PanelType) {
        if (current === panel) setActivePanel('none');
        else open(panel, 'tab');
    }

    return { activePanel, toggle, open };
}
