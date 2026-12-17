<script lang="ts">
    import { Button } from '$lib/components/ui/button';
    import { PreselectedTagField } from '$lib/components/Sampling/PreselectedTagField';
    import type { SelectionExtensionState } from '../useSelectionExtension/useSelectionExtension';

    interface Props {
        sampleType: 'image' | 'video';
        extension: SelectionExtensionState;
        disabled: boolean;
        onchange: (id: string | null | undefined) => void;
    }
    let { sampleType, extension, disabled, onchange }: Props = $props();
    const { value, availability, tagList, retry } = $derived(extension);
    const { tags, loadTags, isLoading, error } = $derived(tagList);
    const kept = $derived('retained' in availability ? availability.retained : undefined);
    const active = $derived(value !== undefined);
</script>

<label class="flex items-center gap-2 text-sm font-medium">
    <input
        type="checkbox"
        checked={active}
        {disabled}
        onchange={(event) => {
            const checked = event.currentTarget.checked;
            onchange(checked ? null : undefined);
            if (checked) void loadTags();
        }}
    />Extend an existing selection
</label>
{#if active}
    {#if $isLoading}
        <p role="status">Loading selection tags…</p>
    {:else if $error}
        <p role="alert">Could not load the selection tags.</p>
        <Button variant="outline" onclick={loadTags} {disabled}>Retry</Button>
    {:else}
        <PreselectedTagField
            label="Selection to extend"
            tags={$tags}
            value={value ?? undefined}
            {disabled}
            onValueChange={(id) => onchange(id ?? null)}
            status={availability.status}
            available={availability.count}
        />
        {#if kept !== undefined}
            <div class="flex items-center justify-between">
                <p class="text-sm">{kept} {kept === 1 ? sampleType : sampleType + 's'} kept.</p>
                <Button
                    variant="link"
                    size="xs"
                    onclick={retry}
                    disabled={disabled || availability.status === 'loading'}
                >
                    Refresh count
                </Button>
            </div>
        {/if}
        {#if availability.status === 'error'}
            <Button variant="outline" onclick={retry} {disabled}>Retry</Button>
        {/if}
    {/if}
{/if}
