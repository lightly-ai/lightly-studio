<script lang="ts">
    interface Props {
        /** Why the ego range cannot be shown. */
        reason: string;
    }

    let { reason }: Props = $props();
</script>

<div class="pointer-events-none flex justify-center pt-2">
    <span
        class="rounded bg-background/80 px-2 py-0.5 text-xs text-muted-foreground"
        data-testid="ego-range-notice"
    >
        {reason}
    </span>
</div>
