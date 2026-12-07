<script lang="ts">
    import type { AutoLabelEstimate, LabelingModelView } from '$lib/api/lightly_studio_local';
    import { Select } from '$lib/components/Select';
    import { Button } from '$lib/components/ui/button';
    import * as Dialog from '$lib/components/ui/dialog';
    import { Input } from '$lib/components/ui/input';
    import {
        describeModel,
        getDefaultAnnotationSource,
        SAM3_CHOICE,
        type AutoLabelFormValues
    } from '../autoLabelForm';
    import AutoLabelOptions from './AutoLabelOptions.svelte';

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

    const modelItems = $derived([
        { value: SAM3_CHOICE, label: 'SAM3 · text prompts', disabled: !!sam3DisabledReason },
        ...models.map((model) => ({ value: model.id, label: describeModel(model) }))
    ]);

    function selectModel(choice: string) {
        values.choice = choice;
        values.annotationSource = getDefaultAnnotationSource(choice);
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
                <div class="space-y-1 text-sm">
                    Model
                    <Select items={modelItems} value={values.choice} onValueChange={selectModel} />
                    {#if values.choice === SAM3_CHOICE && sam3DisabledReason}
                        <p class="text-muted-foreground">{sam3DisabledReason}</p>
                    {/if}
                </div>
                <AutoLabelOptions bind:values />
                <label class="block space-y-1 text-sm">
                    Annotation source
                    <Input bind:value={values.annotationSource} data-testid="auto-label-source" />
                </label>
                {#if estimate && estimate.skipped_samples > 0}
                    <p class="text-sm text-muted-foreground">
                        {estimate.skipped_samples}
                        {sampleNoun} already labeled in this annotation source are skipped.
                    </p>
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
