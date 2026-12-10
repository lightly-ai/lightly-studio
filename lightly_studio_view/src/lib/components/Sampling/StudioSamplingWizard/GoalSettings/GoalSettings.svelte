<script lang="ts">
    import GoalPicker from '../GoalPicker/GoalPicker.svelte';
    import type { useSamplingPresets } from '../useSamplingPresets.svelte';

    interface Props {
        presets: ReturnType<typeof useSamplingPresets>;
        disabled: boolean;
    }
    let { presets, disabled }: Props = $props();
    const { sources, objectSource } = $derived(presets);
    const group = $props.id();
</script>

<GoalPicker goal={presets.goal} {disabled} onchoose={presets.chooseGoal} />
{#if presets.goal === 'diverse'}
    <fieldset {disabled} class="min-w-0 space-y-2 text-sm">
        <legend class="font-medium">Diversity based on</legend>
        <div class="flex flex-wrap gap-x-4 gap-y-1">
            <label class="flex items-center gap-1.5">
                <input
                    type="radio"
                    name={group}
                    checked={objectSource === undefined}
                    onchange={() => presets.chooseObjectSource(undefined)}
                />
                Scenes
            </label>
            <label class="flex items-center gap-1.5">
                <input
                    type="radio"
                    name={group}
                    checked={objectSource !== undefined}
                    disabled={!sources.length}
                    onchange={() => presets.chooseObjectSource('')}
                />
                Annotated objects
            </label>
        </div>
        {#if objectSource !== undefined}
            <label class="block space-y-1">
                <span class="font-medium">Annotation source</span>
                <select
                    class="w-full rounded-md border bg-background p-2"
                    value={objectSource}
                    onchange={(event) => presets.chooseObjectSource(event.currentTarget.value)}
                >
                    {#if objectSource && !sources.some(({ id }) => id === objectSource)}
                        <option value={objectSource} disabled>Source unavailable</option>
                    {/if}
                    <option value="">All eligible sources</option>
                    {#each sources as source (source.id)}
                        <option value={source.id}>{source.name}</option>
                    {/each}
                </select>
            </label>
            <p class="text-xs text-muted-foreground">
                Compare annotated objects and return whole images.
            </p>
        {/if}
    </fieldset>
{/if}
