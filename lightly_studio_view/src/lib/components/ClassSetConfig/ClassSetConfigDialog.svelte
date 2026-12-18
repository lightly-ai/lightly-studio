<script lang="ts">
    import type { Snippet } from 'svelte';
    import { Button } from '#lib/components/index.ts';
    import * as Dialog from '#lib/components/ui/dialog/index.ts';
    import { Input } from '#lib/components/ui/input/index.ts';
    import * as Tabs from '#lib/components/ui/tabs/index.ts';
    import { Select, type SelectItem } from '#lib/components/Select/index.ts';
    import ManualClassSelector from './ManualClassSelector.svelte';
    import type { ClassSetSelection } from './types';

    interface Props {
        /** Two-way bound flag controlling dialog visibility. */
        open: boolean;
        /** Every class label available; bounds top-N and populates the manual selector. */
        allClasses?: string[];
        /** Stable values and labels for manual selection. */
        items?: SelectItem[];
        /** The currently applied selection. Copied into a draft each time the dialog opens. */
        selection: ClassSetSelection;
        /** Sort options for the top-N tab (host-specific ranking criteria). */
        sortItems: SelectItem[];
        /** Sub-title describing which chart the classes belong to. */
        description: string;
        /** Prefix for the dialog's test-ids (e.g. 'class-set', 'distribution-config'). */
        testIdPrefix: string;
        /** Shows an "All" quick action next to the number input. */
        showAllButton?: boolean;
        /** Singular label for the configured chart items. */
        itemNoun?: string;
        /** Plural labels for the configured chart items. */
        itemNounPlural?: string;
        /** Extra controls rendered below the tabs (e.g. coloring options). */
        extraSections?: Snippet;
        /** Invoked with the new selection when the user clicks Apply. The dialog then closes itself. */
        onApply: (selection: ClassSetSelection) => void;
    }

    let {
        open = $bindable(),
        allClasses,
        items,
        selection,
        sortItems,
        description,
        testIdPrefix,
        showAllButton = false,
        itemNoun = 'class',
        itemNounPlural = 'classes',
        extraSections,
        onApply
    }: Props = $props();

    const maxN = $derived(items?.length ?? allClasses?.length);

    const toDraft = (): ClassSetSelection => ({
        mode: selection.mode,
        n: selection.n,
        sortBy: selection.sortBy,
        manualClasses: [...selection.manualClasses]
    });

    // Draft state, synced from the applied selection every time the dialog opens.
    let draft: ClassSetSelection = $state(toDraft());
    $effect(() => {
        if (open) draft = toDraft();
    });

    // The number input can be cleared into a non-finite value; fall back to 1.
    const normalizedN = $derived(
        Number.isFinite(draft.n) ? Math.min(Math.max(draft.n as number, 1), maxN ?? Infinity) : 1
    );
    const canApply = $derived(
        draft.mode === 'topN' ? Number.isFinite(draft.n) : draft.manualClasses.length > 0
    );

    const apply = () => {
        onApply({ ...draft, n: normalizedN });
        open = false;
    };
</script>

<Dialog.Root bind:open>
    <Dialog.Content class="max-w-[420px]">
        <Dialog.Header>
            <Dialog.Title>Configure {itemNounPlural}</Dialog.Title>
            <Dialog.Description>{description}</Dialog.Description>
        </Dialog.Header>
        <Tabs.Root bind:value={draft.mode}>
            <Tabs.List class="grid w-full grid-cols-2">
                <Tabs.Trigger value="topN">Top N</Tabs.Trigger>
                <Tabs.Trigger value="manual">Manual</Tabs.Trigger>
            </Tabs.List>
            <Tabs.Content value="topN">
                <div class="space-y-3 pt-2">
                    <label class="flex items-center justify-between gap-2 text-sm">
                        Number of {itemNounPlural}
                        <span class="flex items-center gap-1">
                            <Input
                                type="number"
                                min={1}
                                max={maxN}
                                bind:value={draft.n}
                                class="h-8 w-24"
                                data-testid={`${testIdPrefix}-top-n`}
                            />
                            {#if showAllButton}
                                <Button
                                    variant="ghost"
                                    buttonProps={{
                                        size: 'sm',
                                        class: 'h-8',
                                        onclick: () => (draft.n = maxN!),
                                        'data-testid': `${testIdPrefix}-all`
                                    }}
                                >
                                    All
                                </Button>
                            {/if}
                        </span>
                    </label>
                    <label class="flex items-center justify-between gap-2 text-sm">
                        Sort by
                        <Select
                            items={sortItems}
                            value={draft.sortBy}
                            size="xs"
                            class="w-44"
                            testId={`${testIdPrefix}-sort-by`}
                            onValueChange={(value) => (draft.sortBy = value)}
                        />
                    </label>
                </div>
            </Tabs.Content>
            <Tabs.Content value="manual">
                <ManualClassSelector
                    bind:selected={draft.manualClasses}
                    {allClasses}
                    {items}
                    {itemNoun}
                    {itemNounPlural}
                    searchTestId={`${testIdPrefix}-search`}
                />
            </Tabs.Content>
        </Tabs.Root>
        {@render extraSections?.()}
        <Dialog.Footer>
            <Button variant="ghost" buttonProps={{ onclick: () => (open = false) }}>Cancel</Button>
            <Button
                variant="default"
                buttonProps={{
                    onclick: apply,
                    disabled: !canApply,
                    'data-testid': `${testIdPrefix}-apply`
                }}
            >
                Apply
            </Button>
        </Dialog.Footer>
    </Dialog.Content>
</Dialog.Root>
