<script lang="ts">
    import Check from '@lucide/svelte/icons/check';
    import { untrack } from 'svelte';
    import { Button } from '#lib/components/ui/button/index.ts';
    import { Input } from '#lib/components/ui/input/index.ts';
    import { getErrorMessage } from '#lib/api/ApiError.ts';
    import { useGlobalStorage } from '#lib/hooks/index.ts';
    import type { SamplingView } from '../samplingScope';
    import { usePreviewMatchCount, type SamplingResult } from '../samplingViewCounts';
    import { previewStatus, type PreviewCountField } from './previewStatus';
    import { useSaveSamplingTag } from './useSaveSamplingTag';
    import type { CurrentViewRequest } from './useSaveCurrentView';

    interface Props {
        name?: string;
        direct?: CurrentViewRequest;
        result?: SamplingResult;
        countField: PreviewCountField;
        viewParams: SamplingView;
        preview: { run: () => void; reset: () => void; disabled: boolean; busy: boolean };
    }
    let { name = $bindable(''), direct, result, countField, viewParams, preview }: Props = $props();
    const snapshot = untrack(() => result);
    const ids = snapshot?.ids ?? [];
    const collectionId = untrack(() => viewParams.collection_id);
    const { selectedSampleIdsByCollection } = useGlobalStorage();
    const sampleType = untrack(() => (viewParams.mode === 'video' ? 'video' : 'image'));
    const quantityFor = (count: number) => (count === 1 ? sampleType : sampleType + 's');
    const save = useSaveSamplingTag(collectionId, ids, sampleType);
    const matches = usePreviewMatchCount(snapshot, () => viewParams);
    let submitting = $state(false);
    export const clearSaveFeedback = () => save.reset();
    export const isSaveLocked = () => submitting;
    const saveHint = snapshot ? 'Save the preview as a new tag.' : 'Sample the current view.';
    const tagName = $derived(name.trim());
    const submitted = $derived(save.variables?.name === tagName || (save.isSuccess && !tagName));
    const saveError = $derived(getErrorMessage(save.error, 'Could not save the tag.'));
    const savedCount = $derived(save.data?.n_samples_selected ?? 0);
    const skipped = $derived(save.data?.n_samples_without_embedding ?? 0);
    const ready = $derived((result || direct) && !preview.busy && !submitting);
    const canSave = $derived(ready && tagName && !(submitted && savedCount > 0));
    const status = $derived.by(() => {
        if (!snapshot) return;
        return previewStatus({
            ids,
            countField,
            quantity: quantityFor(ids.length),
            selected: $selectedSampleIdsByCollection[collectionId],
            visible: matches.isEnabled ? matches.data : ids.length
        });
    });
    const message = $derived(
        submitted && savedCount
            ? `Saved ${savedCount} ${quantityFor(savedCount)} to ${save.variables?.name}.`
            : (status?.warning ?? status?.summary)
    );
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
    {#if submitted && save.isError}
        <p role="alert">{saveError} {status?.warning}</p>
    {:else if submitted && save.isSuccess && !savedCount}
        <p role="alert">No {sampleType}s selected. No tag was created.</p>
    {:else if message}
        <p role="status" class="flex items-start gap-2 text-sm">
            <Check class="mt-0.5 size-4 shrink-0 text-primary" aria-hidden="true" />
            <span class="min-w-0 break-words">{message}</span>
        </p>
    {/if}
    {#if submitted && skipped}
        <p>{skipped} {quantityFor(skipped)} skipped because of missing embeddings.</p>
    {/if}
    <label class="flex flex-col gap-2 text-sm font-medium">
        Result tag
        <Input bind:value={name} disabled={isSaveLocked()} placeholder="New tag name" />
    </label>
    <div class="grid grid-cols-2 gap-2">
        <Button variant="outline" disabled={preview.disabled || submitting} onclick={preview.run}>
            {preview.busy ? 'Previewing…' : 'Preview'}
        </Button>
        <Button type="submit" title={saveHint} disabled={!canSave}>
            {submitting ? 'Saving…' : 'Save tag'}
        </Button>
    </div>
</form>
