<script lang="ts">
    import Lock from '@lucide/svelte/icons/lock';
    import Unlock from '@lucide/svelte/icons/unlock';
    import { Button } from '#lib/components/ui/button/index.ts';
    import { Tooltip } from '#lib/components/ui/tooltip/index.ts';

    interface Props {
        isLocked: boolean;
        onToggle: () => void;
    }

    let { isLocked, onToggle }: Props = $props();

    const label = $derived(isLocked ? 'Unlock annotation' : 'Lock annotation');
    const tooltip = $derived(
        isLocked ? label : `${label}. It can't be changed on any frame until you unlock it.`
    );
</script>

<Tooltip content={tooltip} noTriggerRole>
    <Button
        variant="ghost"
        size="icon"
        class="h-7 w-7 shrink-0 text-muted-foreground"
        onclick={onToggle}
        aria-label={label}
        data-testid="point-cloud-annotation-lock-button"
    >
        {#if isLocked}
            <Lock class="size-4 shrink-0 text-primary" />
        {:else}
            <Unlock class="size-4 shrink-0" />
        {/if}
    </Button>
</Tooltip>
