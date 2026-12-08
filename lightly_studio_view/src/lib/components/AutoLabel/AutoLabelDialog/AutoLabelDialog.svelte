<script lang="ts">
    import type { AutoLabelEstimate, LabelingModelView } from '$lib/api/lightly_studio_local';
    import { Button } from '$lib/components/ui/button';
    import * as Dialog from '$lib/components/ui/dialog';
    import { Input } from '$lib/components/ui/input';
    import { getDefaultAnnotationSource, type AutoLabelFormValues } from '../autoLabelForm';
    import AutoLabelOptions from './AutoLabelOptions.svelte';
    import CoveredSamplesNotice from './CoveredSamplesNotice.svelte';
    import ModelSelect from './ModelSelect.svelte';

    interface Props {
        values: AutoLabelFormValues;
        models: LabelingModelView[];
        sam3DisabledReason: string | null;
        sampleNoun: string;
        estimate?: AutoLabelEstimate;
        canStart: boolean;
        pending: boolean;
        error?: string;
        onStart: () => void;
        onClose: () => void;
    }

    let {
        values = $bindable(),
        models,
        sam3DisabledReason,
        sampleNoun,
        estimate,
        canStart,
        pending,
        error,
        onStart,
        onClose
    }: Props = $props();

    function selectModel(choice: string) {
        values.choice = choice;
        values.annotationSource = getDefaultAnnotationSource(choice);
        values.relabel = false;
    }

    function submit(event: SubmitEvent) {
        event.preventDefault();
        if (canStart && !pending) onStart();
    }
</script>

<Dialog.Root open onOpenChange={(open) => !open && onClose()}>
    <Dialog.Content class="max-h-[90dvh] overflow-y-auto" data-testid="auto-label-dialog">
        <Dialog.Header>
            <Dialog.Title>Auto-label</Dialog.Title>
            <Dialog.Description>
                Label the {estimate?.matched_samples ?? '…'}
                {sampleNoun} that match the current filters and save the annotations.
            </Dialog.Description>
        </Dialog.Header>
        <form onsubmit={submit} novalidate class="space-y-4">
            <fieldset disabled={pending} class="space-y-3">
                <ModelSelect
                    choice={values.choice}
                    {models}
                    {sam3DisabledReason}
                    onSelect={selectModel}
                />
                <AutoLabelOptions bind:values />
                <label class="block space-y-1 text-sm">
                    Annotation source
                    <Input bind:value={values.annotationSource} data-testid="auto-label-source" />
                </label>
                {#if estimate && estimate.covered_samples > 0}
                    <CoveredSamplesNotice
                        coveredSamples={estimate.covered_samples}
                        {sampleNoun}
                        annotationSource={values.annotationSource}
                        bind:relabel={values.relabel}
                    />
                {/if}
            </fieldset>
            {#if error}
                <p role="alert" class="text-sm text-destructive">{error}</p>
            {/if}
            <Dialog.Footer>
                <Button type="button" variant="ghost" onclick={onClose}>Cancel</Button>
                <Button
                    type="submit"
                    disabled={!canStart || pending}
                    data-testid="auto-label-start"
                >
                    Start: {estimate?.samples_to_label ?? 0}
                    {sampleNoun}
                </Button>
            </Dialog.Footer>
        </form>
    </Dialog.Content>
</Dialog.Root>
