<script lang="ts">
    import type { LabelingModelView } from '$lib/api/lightly_studio_local';
    import { Select } from '$lib/components/Select';
    import { describeModel, SAM3_CHOICE } from '../autoLabelForm';

    interface Props {
        choice: string;
        models: LabelingModelView[];
        sam3DisabledReason: string | null;
        onSelect: (choice: string) => void;
    }

    let { choice, models, sam3DisabledReason, onSelect }: Props = $props();
    const items = $derived([
        { value: SAM3_CHOICE, label: 'SAM3 · text prompts', disabled: !!sam3DisabledReason },
        ...models.map((model) => ({ value: model.id, label: describeModel(model) }))
    ]);
</script>

<div class="space-y-1 text-sm">
    Model
    <Select {items} value={choice} onValueChange={onSelect} />
    {#if choice === SAM3_CHOICE && sam3DisabledReason}
        <p class="text-muted-foreground">{sam3DisabledReason}</p>
    {/if}
</div>
