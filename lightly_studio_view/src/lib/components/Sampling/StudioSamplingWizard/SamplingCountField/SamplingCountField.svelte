<script lang="ts">
    import { Input } from '$lib/components/ui/input';
    interface Props {
        sampleType: 'image' | 'video';
        isMaximum?: boolean;
        kept?: number;
        additional?: number | null;
        count: number | null | undefined;
        available: number | undefined;
        isError: boolean;
        disabled: boolean;
        onchange: (value: number | undefined) => void;
    }
    let {
        sampleType,
        isMaximum,
        additional,
        kept,
        count,
        available,
        isError,
        disabled,
        onchange
    }: Props = $props();
    const statusId = $props.id();
    const exceedsAdditional = $derived(additional != null && count != null && count > additional);
    const belowKept = $derived(kept !== undefined && count != null && count < kept);
    const exceedsMaximum = $derived(
        isMaximum && count != null && available !== undefined && available > 0 && count > available
    );
</script>

<label class="space-y-1 text-sm font-medium">
    {isMaximum
        ? `Maximum ${sampleType}s to keep`
        : additional !== undefined
          ? `Additional ${sampleType}s`
          : `Number of ${sampleType}s`}
    <Input
        type="number"
        aria-describedby={statusId}
        aria-invalid={belowKept || exceedsMaximum || exceedsAdditional || undefined}
        min={Math.max(1, kept ?? 0)}
        max={additional ?? available}
        {disabled}
        placeholder={isMaximum ? 'No maximum' : undefined}
        value={Number.isNaN(count) ? null : count}
        oninput={({ currentTarget: input }) =>
            onchange(input.value || input.validity.badInput ? input.valueAsNumber : undefined)}
    />
</label>
<p id={statusId} class="text-sm text-muted-foreground">
    {#if kept !== undefined}The maximum includes the kept {sampleType}s.{/if}
    {#if belowKept}
        Enter a maximum of at least {kept}, or leave it blank.
    {:else if exceedsAdditional}
        Enter {additional} or fewer additional {sampleType}s.
    {:else if exceedsMaximum}
        Enter a maximum of {available} or less, or leave it blank.
    {:else if isMaximum}Leave blank to keep all {sampleType}s that meet the distance threshold. The
        result can be smaller than the maximum.{/if}
    {#if available === undefined}
        {isError ? 'Could not load the current view.' : 'Waiting for the current view…'}
    {:else}
        {available} {available === 1 ? sampleType : sampleType + 's'} in the current view.
    {/if}
</p>
