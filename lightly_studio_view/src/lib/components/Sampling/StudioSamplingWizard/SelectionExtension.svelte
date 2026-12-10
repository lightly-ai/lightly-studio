<script lang="ts">
    import { Button } from '$lib/components/ui/button';
    import { PreselectedTagField } from '$lib/components/Sampling/PreselectedTagField';
    import type { SelectionExtensionState } from './useSelectionExtension.svelte';

    interface Props {
        extension: SelectionExtensionState;
        disabled: boolean;
        onchange: (id: string | null | undefined) => void;
    }
    let { extension, disabled, onchange }: Props = $props();
    const { value, supported, availability, tagList, available, retry } = $derived(extension);
    const { tags, loadTags, isLoading, error } = $derived(tagList);
    const active = $derived(value !== undefined);
    const kept = $derived(
        availability.status === 'eligible' && available !== undefined
            ? available - availability.count
            : undefined
    );
</script>

{#if supported || active}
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
{/if}
{#if active}
    {#if !supported}
        <p class="text-sm">Choose another goal or turn off extension to remove near-duplicates.</p>
    {:else if $error}
        <p role="alert">Could not load the selection tags.</p>
        <Button variant="outline" onclick={loadTags} {disabled}>Retry</Button>
    {:else if $isLoading}
        <p role="status">Loading selection tags…</p>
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
            <p class="text-sm">
                {kept}
                {kept === 1 ? 'image' : 'images'} kept.
            </p>
        {/if}
        {#if availability.status === 'error'}
            <Button variant="outline" onclick={retry} {disabled}>Retry</Button>
        {/if}
    {/if}
{/if}
