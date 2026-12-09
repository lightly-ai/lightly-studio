<script lang="ts">
    import { untrack } from 'svelte';
    import { Button } from '$lib/components/ui/button';
    import { Input } from '$lib/components/ui/input';
    import { getErrorMessage } from '$lib/api/ApiError';
    import { useGlobalStorage } from '$lib/hooks';
    import type { ImagesInfiniteParams } from '$lib/hooks/useImagesInfinite';
    import { usePreviewMatchCount } from './samplingViewCounts';
    import { useSavePreviewTag } from './useSavePreviewTag';
    import type { SamplingPreview } from './useSamplingPreview';

    interface Props {
        snapshot: SamplingPreview;
        current: boolean;
        viewParams: ImagesInfiniteParams;
    }
    let { snapshot, current, viewParams }: Props = $props();
    const { collectionId, ids } = untrack(() => snapshot);
    const { selectedSampleIdsByCollection } = useGlobalStorage();
    const selected = $derived($selectedSampleIdsByCollection[collectionId]?.size ?? 0);
    const save = useSavePreviewTag(collectionId, ids);
    const matches = usePreviewMatchCount(
        collectionId,
        ids,
        () => viewParams,
        () => current
    );
    let name = $state('');
    let submitting = $state(false);
    const submitted = $derived(save.variables === name.trim());
    const canSave = $derived(!!name.trim() && !submitting && !(submitted && save.isSuccess));
    const quantity = $derived(ids.length === 1 ? 'image' : 'images');
    function submit(event: SubmitEvent) {
        event.preventDefault();
        if (!canSave) return;
        submitting = true;
        save.mutate(name.trim(), { onSettled: () => (submitting = false) });
    }
</script>

<p role="status">{selected} {selected === 1 ? 'image' : 'images'} selected in the grid.</p>
{#if matches.isEnabled && matches.data !== undefined}
    <p>
        {matches.data} of {ids.length} previewed {quantity}
        {ids.length === 1 ? 'matches' : 'match'} the current view.
    </p>
{/if}
<form class="flex flex-col gap-2" onsubmit={submit}>
    <label class="space-y-1 text-sm font-medium">
        Result tag
        <Input bind:value={name} disabled={submitting} placeholder="New tag name" />
    </label>
    <p class="text-sm text-muted-foreground">Save all {ids.length} previewed {quantity}.</p>
    <Button type="submit" disabled={!canSave}>{submitting ? 'Saving…' : 'Save tag'}</Button>
    {#if submitted && save.isError}
        <p role="alert">{getErrorMessage(save.error, 'Could not save the tag.')}</p>
    {:else if submitted && save.isSuccess}
        <p role="status">Saved {ids.length} {quantity} to {save.data}.</p>
    {/if}
</form>
