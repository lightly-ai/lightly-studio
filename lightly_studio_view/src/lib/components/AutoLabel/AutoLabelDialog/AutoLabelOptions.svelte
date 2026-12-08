<script lang="ts">
    import { Input } from '$lib/components/ui/input';
    import { Switch } from '$lib/components/ui/switch';
    import { SAM3_CHOICE, type AutoLabelFormValues } from '../autoLabelForm';

    interface Props {
        values: AutoLabelFormValues;
    }

    let { values = $bindable() }: Props = $props();
    const isSam3 = $derived(values.choice === SAM3_CHOICE);
</script>

{#if isSam3}
    <label class="block space-y-1 text-sm">
        Text prompts
        <Input
            bind:value={values.prompts}
            placeholder="car, person"
            data-testid="auto-label-prompts"
        />
        <span class="text-muted-foreground">Each prompt becomes an annotation class.</span>
    </label>
    <label class="block space-y-1 text-sm">
        Max instances per prompt
        <Input type="number" min={1} max={32} bind:value={values.maxInstances} />
    </label>
    <label class="flex items-center justify-between text-sm">
        Save bounding boxes only
        <Switch bind:checked={values.boxesOnly} />
    </label>
{:else}
    <label class="block space-y-1 text-sm">
        Annotation classes to keep (optional)
        <Input bind:value={values.classNames} placeholder="All classes of the model" />
    </label>
{/if}
<label class="block space-y-1 text-sm">
    Confidence threshold
    <Input type="number" min={0} max={1} step={0.05} bind:value={values.threshold} />
</label>
