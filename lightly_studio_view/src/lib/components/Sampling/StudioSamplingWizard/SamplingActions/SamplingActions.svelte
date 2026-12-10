<script lang="ts">
    import { untrack } from 'svelte';
    import { Button } from '$lib/components/ui/button';
    import { Input } from '$lib/components/ui/input';
    import { getErrorMessage } from '$lib/api/ApiError';
    import { useGlobalStorage } from '$lib/hooks';
    import type { ImagesInfiniteParams } from '$lib/hooks/useImagesInfinite';
    import { usePreviewMatchCount, type SamplingResult } from '../samplingViewCounts';
    import { TagAssignmentError, useSavePreviewTag } from './useSavePreviewTag';

    interface Props {
        result?: SamplingResult;
        viewParams: ImagesInfiniteParams;
        preview: { run: () => void; disabled: boolean; busy: boolean };
    }
    let { result, viewParams, preview }: Props = $props();
    const snapshot = untrack(() => result);
    const ids = snapshot?.ids ?? [];
    const collectionId = untrack(() => viewParams.collection_id);
    const { selectedSampleIdsByCollection } = useGlobalStorage();
    const selected = $derived($selectedSampleIdsByCollection[collectionId]?.size ?? 0);
    const save = useSavePreviewTag(collectionId, ids);
    const matches = usePreviewMatchCount(snapshot, () => viewParams);
    let name = $state('');
    let submitting = $state(false);
    export function isSaveLocked() {
        return submitting || save.error instanceof TagAssignmentError;
    }
    const tagName = $derived(name.trim());
    const submitted = $derived(save.variables === tagName);
    const canSave = $derived(result && tagName && !submitting && !(submitted && save.isSuccess));
    const quantity = $derived(ids.length === 1 ? 'image' : 'images');
    function submit(event: SubmitEvent) {
        event.preventDefault();
        if (!canSave) return;
        submitting = true;
        save.mutate(tagName, { onSettled: () => (submitting = false) });
    }
</script>

<form class="flex flex-col gap-2" onsubmit={submit}>
    {#if result}
        <p role="status">{selected} {selected === 1 ? 'image' : 'images'} selected in the grid.</p>
        {#if matches.isEnabled && matches.data !== undefined}
            <p>
                {matches.data} of {ids.length} previewed {quantity}
                {ids.length === 1 ? 'matches' : 'match'} the current view.
            </p>
        {/if}
        <label class="space-y-1 text-sm font-medium">
            Result tag
            <Input bind:value={name} disabled={isSaveLocked()} placeholder="New tag name" />
        </label>
        <p class="text-sm text-muted-foreground">Save all {ids.length} previewed {quantity}.</p>
    {/if}
    <div class="grid grid-cols-2 gap-2">
        <Button
            variant="outline"
            disabled={preview.disabled || isSaveLocked()}
            onclick={preview.run}
        >
            {preview.busy ? 'Previewing…' : 'Preview'}
        </Button>
        <Button type="submit" disabled={!canSave}>{submitting ? 'Saving…' : 'Save tag'}</Button>
    </div>
    {#if submitted && save.isError}
        <p role="alert">{getErrorMessage(save.error, 'Could not save the tag.')}</p>
    {:else if submitted && save.isSuccess}
        <p role="status">Saved {ids.length} {quantity} to {save.data}.</p>
    {/if}
</form>
