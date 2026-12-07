<script lang="ts">
    import AutoLabelDialog from '../AutoLabelDialog/AutoLabelDialog.svelte';
    import { createDefaultValues, SAM3_CHOICE } from '../autoLabelForm';
    import { useAutoLabel, type AutoLabelSampleType } from '../useAutoLabel/useAutoLabel.svelte';

    interface Props {
        collectionId: string;
        sampleType: AutoLabelSampleType;
        onClose: () => void;
    }

    let { collectionId, sampleType, onClose }: Props = $props();
    let values = $state(createDefaultValues(SAM3_CHOICE, []));
    let isPrefilled = false;
    const autoLabel = useAutoLabel(() => ({
        collectionId,
        sampleType,
        values,
        onStarted: () => onClose()
    }));

    // The existing annotation classes are the first SAM3 prompts. They load after the dialog opens.
    $effect(() => {
        if (isPrefilled || autoLabel.existingClassNames.length === 0) return;
        isPrefilled = true;
        if (!values.prompts) values.prompts = autoLabel.existingClassNames.join(', ');
    });
</script>

<AutoLabelDialog
    bind:values
    models={autoLabel.models}
    sam3DisabledReason={autoLabel.sam3DisabledReason}
    sampleNoun={sampleType === 'image' ? 'images' : 'video frames'}
    estimate={autoLabel.estimate}
    canStart={autoLabel.canStart}
    pending={autoLabel.pending}
    error={autoLabel.error}
    onStart={autoLabel.start}
    {onClose}
/>
