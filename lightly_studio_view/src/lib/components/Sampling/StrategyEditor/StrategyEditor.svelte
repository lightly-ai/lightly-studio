<script lang="ts">
    import Info from '@lucide/svelte/icons/info';

    import StrategyMenu from './StrategyMenu/StrategyMenu.svelte';
    import StrategyCard from '#lib/components/Sampling/StrategyCard/StrategyCard.svelte';
    import { Label } from '#lib/components/ui/label/index.ts';
    import { useStrategyOptions } from '../useSamplingCombinationDialog/useStrategyOptions.svelte';
    import type { useTags } from '#lib/hooks/index.ts';
    import type { useStrategyBuilder } from '#lib/hooks/useStrategyBuilder/index.ts';
    import { useStrategyActions } from './useStrategyActions';
    interface Props {
        collectionId: string;
        builder: ReturnType<typeof useStrategyBuilder>;
        tagList: Pick<ReturnType<typeof useTags>, 'tags' | 'isLoading' | 'error'>;
        isVideoCollection: boolean;
        isSequenceCollection: boolean;
    }
    const { collectionId, builder, tagList, isVideoCollection, isSequenceCollection }: Props =
        $props();
    const { tags, isLoading, error } = $derived(tagList);
    const { instances } = $derived(builder);
    const actions = useStrategyActions({ collection: () => collectionId, builder: () => builder });
    const strategyOptions = useStrategyOptions(() => collectionId);
    const fields = strategyOptions.fields;
</script>

<StrategyMenu
    {fields}
    instances={$instances}
    hasTags={$tags.length > 0}
    tagStatus={$isLoading ? 'pending' : $error ? 'error' : 'success'}
    {isVideoCollection}
    {isSequenceCollection}
    onAdd={actions.add}
    onMenuOpen={actions.menuOpen}
/>

{#if $instances.length > 0}
    <div class="grid gap-3">
        <Label class="text-foreground">Strategies</Label>
        {#each $instances as instance (instance.id)}
            <StrategyCard
                {instance}
                tags={$tags}
                annotationLabels={fields.annotationLabels}
                annotationSourceOptions={fields.annotationSourceOptions}
                croppableAnnotationSourceOptions={fields.croppableAnnotationSourceOptions}
                metadataFieldNames={fields.metadataFieldNames}
                categoricalMetadataFieldNames={fields.categoricalMetadataFieldNames}
                metadataValuesByKey={strategyOptions.metadataValuesByKey}
                isDuplicateDisabled={instance.type === 'diversity' ||
                    instance.type === 'deduplication' ||
                    instance.type === 'subpart_diversity'}
                onRemove={() => actions.remove(instance)}
                onDuplicate={() => actions.duplicate(instance)}
                onUpdate={(params) => builder.updateParams(instance.id, params)}
                onToggleExpand={() => builder.toggleExpand(instance.id)}
            />
        {/each}
        <span class="flex items-center gap-1 text-xs text-muted-foreground">
            <Info class="size-3 shrink-0" />
            The order of strategies does not affect the result.
        </span>
    </div>
{/if}
