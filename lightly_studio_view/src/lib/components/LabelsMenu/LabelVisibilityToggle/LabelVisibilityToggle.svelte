<script lang="ts">
    import Eye from '@lucide/svelte/icons/eye';
    import EyeOff from '@lucide/svelte/icons/eye-off';
    import { Tooltip } from '#lib/components/ui/tooltip/index.ts';
    import { cn } from '#lib/utils/shadcn.ts';

    interface Props {
        /** Whether the annotation class is hidden */
        isHidden: boolean;
        /** The annotation class name */
        labelName: string;
        /** Called when the user toggles the annotation class visibility */
        toggleClassVisibility: (labelName: string) => void;
    }

    let { isHidden, labelName, toggleClassVisibility }: Props = $props();

    const action = $derived(isHidden ? 'Show annotation class' : 'Hide annotation class');
</script>

<!-- One button for both states, so it keeps the keyboard focus when it toggles. -->
<Tooltip content={action} noTriggerRole>
    <button
        type="button"
        aria-label="{action} {labelName}"
        data-testid="label-visibility-toggle"
        class={cn(
            'flex shrink-0 items-center',
            !isHidden && 'opacity-0 focus:opacity-100 group-hover:opacity-100'
        )}
        onclick={() => toggleClassVisibility(labelName)}
    >
        {#if isHidden}
            <EyeOff class="size-4 text-muted-foreground" />
        {:else}
            <Eye class="size-4" />
        {/if}
    </button>
</Tooltip>
