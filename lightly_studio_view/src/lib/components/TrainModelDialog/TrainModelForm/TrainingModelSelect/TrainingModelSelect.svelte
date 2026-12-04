<script lang="ts">
    import { Select } from '$lib/components/Select';
    import { Label } from '$lib/components/ui/label';
    import type { TrainingModelName } from '$lib/api/lightly_studio_local/types.gen';
    import { MODEL_LABELS, isTrainingModelName } from '../../TrainModelDialog.helpers';

    interface Props {
        value: TrainingModelName;
        onValueChange: (value: TrainingModelName) => void;
    }

    let { value, onValueChange }: Props = $props();

    const items = Object.entries(MODEL_LABELS).map(([modelName, label]) => ({
        value: modelName,
        label
    }));

    const handleValueChange = (selected: string) => {
        if (isTrainingModelName(selected)) onValueChange(selected);
    };
</script>

<div class="grid gap-2">
    <Label class="text-foreground">Model</Label>
    <Select {items} {value} onValueChange={handleValueChange} testId="training-model-select" />
</div>
