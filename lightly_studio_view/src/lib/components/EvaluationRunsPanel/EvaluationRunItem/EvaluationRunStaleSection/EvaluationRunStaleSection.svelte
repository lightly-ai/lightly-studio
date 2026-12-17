<script lang="ts">
    // Only a user who may edit the run sees the hint to rerun it.
    const { canEdit }: { canEdit: boolean } = $props();
</script>

<section data-testid="evaluation-run-stale-section">
    <p class="text-sm text-muted-foreground">
        Annotations changed.
        {#if canEdit}Edit the settings and rerun to update these results.{/if}
    </p>
</section>
