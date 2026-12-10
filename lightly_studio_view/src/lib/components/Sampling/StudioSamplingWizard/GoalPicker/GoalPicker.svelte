<script lang="ts">
    import Check from '@lucide/svelte/icons/check';
    import ChevronDown from '@lucide/svelte/icons/chevron-down';
    import { buttonVariants } from '$lib/components/ui/button';
    import { panelGoals, type PanelGoal } from '../../samplingGoals';

    interface Props {
        goal: PanelGoal;
        disabled: boolean;
        onchoose: (value: PanelGoal) => void;
    }
    let { goal, disabled, onchoose }: Props = $props();
    let expanded = $state(false);
    let trigger: HTMLButtonElement;
    const choicesId = $props.id();
    const title = $derived(panelGoals.find((option) => option.id === goal)?.title);

    function choose(value: PanelGoal) {
        if (value !== goal) onchoose(value);
        expanded = false;
        trigger.focus();
    }
</script>

<fieldset {disabled} class="min-w-0 space-y-2">
    <legend class="text-sm font-medium">Goal</legend>
    <button
        type="button"
        bind:this={trigger}
        aria-label={`Change goal: ${title}`}
        aria-expanded={expanded}
        aria-controls={choicesId}
        class={buttonVariants({ variant: 'outline', class: 'w-full justify-between' })}
        onclick={() => (expanded = !expanded)}
    >
        {title}<ChevronDown class="size-4 shrink-0 text-muted-foreground" />
    </button>
    <div id={choicesId} hidden={!expanded} class="overflow-hidden rounded-md border">
        {#each panelGoals as option (option.id)}
            <button
                type="button"
                disabled={option.id === 'representative'}
                aria-pressed={option.id === goal}
                class="flex w-full items-start gap-2 border-b p-2.5 text-left text-sm last:border-0 hover:bg-accent disabled:opacity-55"
                onclick={() => {
                    if (option.id !== 'representative') choose(option.id);
                }}
            >
                <span class="flex-1">
                    <span class="block font-medium">{option.title}</span>
                    <span class="mt-0.5 block text-xs text-muted-foreground">
                        {option.id === 'representative'
                            ? 'Unavailable while preset weights are being evaluated.'
                            : option.description}
                    </span>
                </span>
                {#if option.id === goal}<Check class="size-4 shrink-0" />{/if}
            </button>
        {/each}
    </div>
</fieldset>
