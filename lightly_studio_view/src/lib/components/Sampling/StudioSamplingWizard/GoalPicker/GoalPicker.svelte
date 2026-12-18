<script lang="ts">
    import Check from '@lucide/svelte/icons/check';
    import ChevronDown from '@lucide/svelte/icons/chevron-down';
    import { Button } from '#lib/components/ui/button/index.ts';
    import { samplingGoals, type PanelGoal } from '../../samplingGoals';

    interface Props {
        goal: PanelGoal | 'custom';
        disabled: boolean;
        unavailable?: Partial<Record<PanelGoal, string>>;
        onchoose: (value: PanelGoal) => void;
    }
    let { goal, disabled, unavailable = {}, onchoose }: Props = $props();
    let expanded = $state(false);
    let trigger = $state<HTMLButtonElement | null>(null);
    const choicesId = $props.id();
    const title = $derived(
        samplingGoals.find((option) => option.id === goal)?.title ?? 'Custom combination'
    );

    function choose(value: PanelGoal) {
        if (value !== goal) onchoose(value);
        expanded = false;
        trigger?.focus();
    }
</script>

<fieldset {disabled} class="min-w-0 space-y-2">
    <legend class="text-sm font-medium">Goal</legend>
    <Button
        variant="outline"
        bind:ref={trigger}
        aria-label={`Change goal: ${title}`}
        aria-expanded={expanded}
        aria-controls={choicesId}
        class="w-full justify-between"
        onclick={() => (expanded = !expanded)}
    >
        {title}<ChevronDown class="size-4 shrink-0 text-muted-foreground" />
    </Button>
    <div id={choicesId} hidden={!expanded} class="overflow-hidden rounded-md border">
        {#each samplingGoals as option (option.id)}
            {@const reason =
                option.id === 'representative'
                    ? 'Unavailable while preset weights are being evaluated.'
                    : unavailable[option.id]}
            <button
                type="button"
                disabled={Boolean(reason)}
                aria-pressed={option.id === goal}
                class="flex w-full items-start gap-2 border-b p-2.5 text-left text-sm last:border-0 enabled:hover:bg-accent disabled:opacity-55"
                onclick={() => {
                    if (option.id !== 'representative') choose(option.id);
                }}
            >
                <span class="flex-1">
                    <span class="block font-medium">{option.title}</span>
                    <span class="mt-0.5 block text-xs text-muted-foreground">
                        {reason ?? option.description}
                    </span>
                </span>
                {#if option.id === goal}<Check class="size-4 shrink-0" />{/if}
            </button>
        {/each}
    </div>
</fieldset>
