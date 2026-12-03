<script lang="ts">
    import * as Tabs from '$lib/components/ui/tabs';
    import { useGlobalStorage } from '$lib/hooks/useGlobalStorage';
    import { isOverlayTarget, isTextInputTarget } from '$lib/utils';

    const { historyCount }: { historyCount: number } = $props();

    const TOGGLE_KEY = 'h';
    const { sampleDetailsSidePanelTab } = useGlobalStorage();

    function isToggleKey(event: KeyboardEvent): boolean {
        const hasModifier = event.altKey || event.ctrlKey || event.metaKey || event.shiftKey;
        return (
            event.key.toLowerCase() === TOGGLE_KEY &&
            !hasModifier &&
            !event.repeat &&
            !isTextInputTarget(event.target) &&
            !isOverlayTarget(event.target)
        );
    }

    function onKeyDown(event: KeyboardEvent) {
        if (!isToggleKey(event)) return;
        sampleDetailsSidePanelTab.update((tab) => (tab === 'details' ? 'history' : 'details'));
    }
</script>

<svelte:window onkeydown={onKeyDown} />

<Tabs.Root
    value={$sampleDetailsSidePanelTab}
    onValueChange={(tab) => sampleDetailsSidePanelTab.set(tab as 'details' | 'history')}
>
    <Tabs.List class="grid w-full grid-cols-2">
        <Tabs.Trigger value="details">Details</Tabs.Trigger>
        <Tabs.Trigger value="history" title="History (H)">
            History
            {#if historyCount > 0}
                <span class="ml-1.5 rounded-full bg-muted px-1.5 text-[10px]">{historyCount}</span>
            {/if}
        </Tabs.Trigger>
    </Tabs.List>
</Tabs.Root>
