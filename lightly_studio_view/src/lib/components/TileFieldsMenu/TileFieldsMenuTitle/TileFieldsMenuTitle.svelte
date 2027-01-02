<script lang="ts">
    import { Button } from '#lib/components/ui/button/index.ts';

    interface Props {
        isChanged: boolean;
        onReset: () => void;
    }

    const { isChanged, onReset }: Props = $props();
</script>

<div class="flex items-center justify-between border-b px-3 py-2 text-xs">
    <span class="font-semibold">Show on thumbnails</span>
    {#if isChanged}
        <Button
            variant="link"
            size="sm"
            class="h-auto p-0 text-xs text-muted-foreground underline hover:text-foreground"
            onclick={onReset}
        >
            Reset
        </Button>
    {/if}
</div>
