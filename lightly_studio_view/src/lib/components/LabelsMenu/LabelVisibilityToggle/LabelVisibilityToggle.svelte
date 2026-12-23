<script lang="ts">
    import Eye from '@lucide/svelte/icons/eye';
    import EyeOff from '@lucide/svelte/icons/eye-off';
    import { Tooltip } from '#lib/components/ui/tooltip/index.ts';

    interface Props {
        /** Whether the annotation class is hidden */
        isHidden: boolean;
        /** The annotation class name */
        labelName: string;
        /** Called when the user toggles the annotation class visibility */
        toggleClassVisibility: (labelName: string) => void;
    }

    let { isHidden, labelName, toggleClassVisibility }: Props = $props();
</script>

{#if isHidden}
    <Tooltip content="Show annotation class">
        <button
            type="button"
            aria-label="Show annotation class {labelName}"
            data-testid="label-visibility-toggle"
            class="flex shrink-0 items-center"
            onclick={() => toggleClassVisibility(labelName)}
        >
            <EyeOff class="size-4 text-muted-foreground" />
        </button>
    </Tooltip>
{:else}
    <Tooltip content="Hide annotation class">
        <button
            type="button"
            aria-label="Hide annotation class {labelName}"
            data-testid="label-visibility-toggle"
            class="flex shrink-0 items-center opacity-0 focus:opacity-100 group-hover:opacity-100"
            onclick={() => toggleClassVisibility(labelName)}
        >
            <Eye class="size-4" />
        </button>
    </Tooltip>
{/if}
