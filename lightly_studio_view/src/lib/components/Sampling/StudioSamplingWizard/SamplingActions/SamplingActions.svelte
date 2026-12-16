<script lang="ts">
    import { untrack } from 'svelte';
    import { Button } from '$lib/components/ui/button';
    import { Input } from '$lib/components/ui/input';
    import { getErrorMessage } from '$lib/api/ApiError';
    import { useGlobalStorage } from '$lib/hooks';
    import type { SamplingView } from '../samplingScope';
    import { usePreviewMatchCount, type SamplingResult } from '../samplingViewCounts';
    import { TagAssignmentError, useSaveSamplingTag } from './useSaveSamplingTag';
    import type { CurrentViewRequest } from './useSaveCurrentView';

    interface Props {
        name?: string;
        direct?: CurrentViewRequest;
        result?: SamplingResult;
        viewParams: SamplingView;
        preview: { run: () => void; reset: () => void; disabled: boolean; busy: boolean };
    }
    let { name = $bindable(''), direct, result, viewParams, preview }: Props = $props();
    const snapshot = untrack(() => result);
    const ids = snapshot?.ids ?? [];
    const collectionId = untrack(() => viewParams.collection_id);
    const { selectedSampleIdsByCollection } = useGlobalStorage();
    const selected = $derived($selectedSampleIdsByCollection[collectionId]?.size ?? 0);
    const sampleType = untrack(() => (viewParams.mode === 'video' ? 'video' : 'image'));
    const quantityFor = (count: number) => (count === 1 ? sampleType : sampleType + 's');
    const save = useSaveSamplingTag(collectionId, ids, sampleType);
    const matches = usePreviewMatchCount(snapshot, () => viewParams);
    let submitting = $state(false);
    export function clearSaveFeedback() {
        save.reset();
    }
    export function isSaveLocked() {
        return submitting || save.error instanceof TagAssignmentError;
    }
    const disablePreview = $derived(preview.disabled || isSaveLocked());
    const tagName = $derived(name.trim());
    const submitted = $derived(save.variables?.name === tagName || (save.isSuccess && !tagName));
    const savedCount = $derived(save.data?.n_samples_selected ?? 0);
    const skipped = $derived(save.data?.n_samples_without_embedding ?? 0);
    const ready = $derived((result || direct) && !preview.busy && !submitting);
    const canSave = $derived(ready && tagName && !(submitted && savedCount > 0));
    const quantity = $derived(quantityFor(ids.length));
    function submit(event: SubmitEvent) {
        event.preventDefault();
        if (!canSave) return;
        submitting = true;
        if (!result) preview.reset();
        const params = { name: tagName, direct: result ? undefined : direct };
        save.mutate(params, {
            onSettled(data) {
                submitting = false;
                if (data?.n_samples_selected) name = '';
            }
        });
    }
</script>

<form class="flex flex-col gap-2" onsubmit={submit}>
    {#if result}
        <p role="status">{selected} {quantityFor(selected)} selected in the grid.</p>
        {#if matches.isEnabled && matches.data !== undefined}
            <p>
                {matches.data} of {ids.length} previewed {quantity}
                {ids.length === 1 ? 'matches' : 'match'} the current view.
            </p>
        {/if}
        <p class="text-sm text-muted-foreground">Save all {ids.length} previewed {quantity}.</p>
    {:else}
        <p class="text-sm text-muted-foreground">Save a new tag by sampling the current view.</p>
    {/if}
    <label class="space-y-1 text-sm font-medium">
        Result tag
        <Input bind:value={name} disabled={isSaveLocked()} placeholder="New tag name" />
    </label>
    <div class="grid grid-cols-2 gap-2">
        <Button variant="outline" disabled={disablePreview} onclick={preview.run}>
            {preview.busy ? 'Previewing…' : 'Preview'}
        </Button>
        <Button type="submit" disabled={!canSave}>{submitting ? 'Saving…' : 'Save tag'}</Button>
    </div>
    {#if submitted && save.isError}
        <p role="alert">{getErrorMessage(save.error, 'Could not save the tag.')}</p>
    {:else if submitted && save.isSuccess}
        {#if savedCount}
            <p role="status">
                Saved {savedCount}
                {quantityFor(savedCount)} to {save.variables?.name}.
            </p>
        {:else}
            <p role="alert">No {sampleType}s selected. No tag was created.</p>
        {/if}
        {#if skipped}
            <p>
                {skipped}
                {quantityFor(skipped)} skipped because of missing embeddings.
            </p>
        {/if}
    {/if}
</form>
