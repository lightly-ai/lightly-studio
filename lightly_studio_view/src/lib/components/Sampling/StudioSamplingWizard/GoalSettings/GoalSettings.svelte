<script lang="ts">
    import { Select } from '$lib/components/Select';
    import type { PanelGoal } from '../../samplingGoals';
    import { MinimumDistanceField } from '$lib/components/Sampling/forms/MinimumDistanceField';
    import GoalPicker from '../GoalPicker/GoalPicker.svelte';

    interface Props {
        sampleType: 'image' | 'video';
        goal: PanelGoal;
        custom?: boolean;
        unavailable?: Partial<Record<PanelGoal, string>>;
        minimumDistance: number;
        objectSource?: string;
        sources: { id: string; name: string }[];
        disabled: boolean;
        onchange: () => void;
    }
    let {
        sampleType,
        goal = $bindable(),
        custom = false,
        minimumDistance = $bindable(),
        objectSource = $bindable(),
        sources,
        unavailable,
        disabled,
        onchange
    }: Props = $props();
    const allSources = 'all';
    const items = $derived([
        { value: allSources, label: 'All eligible sources' },
        ...sources.map(({ id, name }) => ({ value: id, label: name }))
    ]);
    function chooseSource(value: string | undefined) {
        objectSource = value;
        onchange();
    }
    const group = $props.id();
</script>

<GoalPicker
    goal={custom ? 'custom' : goal}
    unavailable={sampleType === 'video'
        ? { ...unavailable, similar: 'Tagged examples require image embeddings.' }
        : unavailable}
    {disabled}
    onchoose={(value) => {
        goal = value;
        onchange();
    }}
/>
{#if sampleType === 'image' && !custom && goal === 'diverse'}
    <fieldset {disabled} class="min-w-0 space-y-2 text-sm">
        <legend class="font-medium">Diversity based on</legend>
        <div class="flex flex-wrap gap-x-4 gap-y-1">
            <label class="flex items-center gap-1.5">
                <input
                    type="radio"
                    name={group}
                    checked={objectSource === undefined}
                    onchange={() => chooseSource(undefined)}
                />
                Scenes
            </label>
            <label class="flex items-center gap-1.5">
                <input
                    type="radio"
                    name={group}
                    checked={objectSource !== undefined}
                    disabled={!sources.length}
                    onchange={() => chooseSource('')}
                />
                Annotated objects
            </label>
        </div>
        {#if objectSource !== undefined}
            <div class="space-y-1">
                <label for={group + '-source'} class="font-medium">Annotation source</label>
                <Select
                    {items}
                    {disabled}
                    class="w-full"
                    selectProps={{ id: group + '-source' }}
                    value={objectSource || allSources}
                    triggerLabel={objectSource && !sources.some(({ id }) => id === objectSource)
                        ? 'Annotation source unavailable'
                        : undefined}
                    onValueChange={(value) => chooseSource(value === allSources ? '' : value)}
                />
            </div>
            <p class="text-xs text-muted-foreground">
                Compare annotated objects and return whole images.
            </p>
        {/if}
    </fieldset>
{:else if !custom && goal === 'deduplicate'}
    <MinimumDistanceField
        distance={minimumDistance}
        {disabled}
        onchange={(distance) => {
            minimumDistance = distance;
            onchange();
        }}
    />
{/if}
