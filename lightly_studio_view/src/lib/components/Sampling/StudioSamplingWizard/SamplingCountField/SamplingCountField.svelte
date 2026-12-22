<script lang="ts">
    import { Input } from '#lib/components/ui/input/index.ts';
    interface Props {
        sampleType: 'image' | 'video';
        isMaximum?: boolean;
        kept?: number;
        additional?: number | null;
        checkingTag?: boolean;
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
        checkingTag,
        kept,
        count,
        available,
        isError,
        disabled,
        onchange
    }: Props = $props();
    const inputId = $props.id();
    const availableId = inputId + '-available';
    const statusId = inputId + '-status';
    const limit = $derived(checkingTag || additional === undefined ? available : additional);
    const minimum = $derived(checkingTag ? undefined : kept);
    const maximum = $derived(checkingTag && isMaximum ? undefined : (limit ?? available));
    const exceedsAdditional = $derived(
        !checkingTag && additional != null && count != null && count > additional
    );
    const loadFailed = $derived(available === undefined && isError);
    const showHint = $derived(isMaximum || exceedsAdditional || loadFailed);
    const loading = $derived(checkingTag || (available === undefined && !isError));
    const belowKept = $derived(minimum !== undefined && count != null && count < minimum);
    const exceedsMaximum = $derived(
        isMaximum && count != null && maximum !== undefined && maximum > 0 && count > maximum
    );
</script>

<div class="space-y-1 text-sm">
    <div class="flex flex-wrap items-baseline justify-between gap-x-2">
        <label for={inputId} class="font-medium">
            {isMaximum
                ? `Maximum ${sampleType}s to keep`
                : additional !== undefined
                  ? `Additional ${sampleType}s`
                  : `Number of ${sampleType}s`}
        </label>
        <span id={availableId} class="text-muted-foreground">
            {#if loading}
                Loading…
            {:else if limit != null}
                {limit} available
            {/if}
        </span>
    </div>
    <Input
        id={inputId}
        type="number"
        aria-describedby={showHint ? `${availableId} ${statusId}` : availableId}
        aria-invalid={belowKept || exceedsMaximum || exceedsAdditional || undefined}
        min={Math.max(1, minimum ?? 0)}
        max={maximum}
        {disabled}
        placeholder={isMaximum ? 'No maximum' : undefined}
        value={Number.isNaN(count) ? null : count}
        oninput={({ currentTarget: input }) =>
            onchange(input.value || input.validity.badInput ? input.valueAsNumber : undefined)}
    />
    {#if showHint}
        <p id={statusId} class="text-muted-foreground">
            {#if kept !== undefined}The maximum includes the kept {sampleType}s.{/if}
            {#if belowKept}
                Enter a maximum of at least {minimum}, or leave it blank.
            {:else if exceedsAdditional}
                Enter {additional} or fewer additional {sampleType}s.
            {:else if exceedsMaximum}
                Enter a maximum of {maximum} or less, or leave it blank.
            {:else if isMaximum}Leave blank to keep all {sampleType}s that meet the distance
                threshold. The result can be smaller than the maximum.{/if}
            {#if loadFailed}Could not load the current view.{/if}
        </p>
    {/if}
</div>
