<script lang="ts">
    import { Button } from '#lib/components/index.ts';
    import { Select } from '#lib/components/Select/index.ts';
    import { goto } from '$app/navigation';
    import { cn } from '#lib/utils/shadcn.ts';
    import type { NavigationMenuItem } from '../NavigationMenu/types';

    interface Props {
        item: NavigationMenuItem;
        siblings?: NavigationMenuItem[];
        // Replaces the displayed title. The test id keeps the title, so selectors stay stable.
        label?: string;
    }

    const { item, siblings = [], label }: Props = $props();

    const hasSiblings = $derived(siblings.length > 0);
    const displayedTitle = $derived(label || item.title);
    const testId = $derived(`navigation-menu-${item.title.toLowerCase()}`);

    const selectItems = $derived(
        siblings.map((sibling) => ({
            value: sibling.id,
            label: sibling.title,
            icon: sibling.icon,
            testId: `navigation-dropdown-${sibling.title.toLowerCase()}`
        }))
    );

    let selectedValue = $state<string | undefined>(undefined);

    const handleValueChange = (value: string) => {
        const sibling = siblings.find((s) => s.id === value);
        selectedValue = undefined;
        if (sibling) {
            goto(sibling.href);
        }
    };
</script>

{#if hasSiblings}
    <Select
        bind:value={selectedValue}
        triggerLabel={displayedTitle}
        icon={item.icon}
        items={selectItems}
        onValueChange={handleValueChange}
        hideSelectionMarker
        itemsAsLinks
        variant="ghost"
        class={cn(item.isSelected && 'bg-accent')}
        {testId}
    />
{:else}
    <Button
        icon={item.icon}
        buttonProps={{
            href: item.href,
            'data-testid': testId,
            class: cn(item.isSelected && 'bg-accent')
        }}
    >
        {displayedTitle}
    </Button>
{/if}
