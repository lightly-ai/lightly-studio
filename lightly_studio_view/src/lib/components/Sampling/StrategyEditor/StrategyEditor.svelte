<script lang="ts">
    import type { QueryStatus } from '@tanstack/svelte-query';
    import Info from '@lucide/svelte/icons/info';

    import AddStrategyButton from '$lib/components/Sampling/AddStrategyButton.svelte';
    import StrategyCard from '$lib/components/Sampling/StrategyCard/StrategyCard.svelte';
    import { Label } from '$lib/components/ui/label';
    import { useStrategyOptions } from '../useSamplingCombinationDialog/useStrategyOptions.svelte';
    import type { useStrategyBuilder, StrategySummaryTag } from '$lib/hooks/useStrategyBuilder';
    import { useStrategyActions } from './useStrategyActions';
    interface Props {
        collectionId: string;
        builder: ReturnType<typeof useStrategyBuilder>;
        tags: StrategySummaryTag[];
        isVideoCollection?: boolean;
        isSequenceCollection?: boolean;
    }
    const {
        collectionId,
        builder,
        tags,
        isVideoCollection = false,
        isSequenceCollection = false
    }: Props = $props();
    const { instances } = $derived(builder);
    const actions = useStrategyActions(
        () => collectionId,
        () => builder
    );
    const lacksCropEmbeddings = $derived(isVideoCollection || isSequenceCollection);
    const strategyOptions = useStrategyOptions(() => collectionId);
    const fields = strategyOptions.fields;
    function loadingProblem(status: QueryStatus, subject: string) {
        if (status === 'pending') return `Loading ${subject}…`;
        if (status === 'error') return `Could not load ${subject}.`;
    }
    const metadataProblem = $derived(loadingProblem(fields.metadataStatus, 'metadata fields'));
    const classesProblem = $derived(loadingProblem(fields.labelsStatus, 'annotation classes'));

    const hasDiversity = $derived($instances.some((i) => i.type === 'diversity'));
    const hasDeduplication = $derived($instances.some((i) => i.type === 'deduplication'));
    const hasSubpartDiversity = $derived($instances.some((i) => i.type === 'subpart_diversity'));
</script>

<div class="w-full">
    <AddStrategyButton
        diversityDisabledReason={hasDiversity
            ? 'Only one diversity strategy can be added per selection.'
            : undefined}
        deduplicationDisabledReason={hasDeduplication
            ? 'Only one deduplication strategy can be added per selection.'
            : undefined}
        similarityDisabledReason={isVideoCollection
            ? 'Not available for video collections. Similarity selection requires image embeddings.'
            : tags.length === 0
              ? 'No sample tags in this collection. Create a sample tag first to use as the similarity reference.'
              : undefined}
        metadataWeightingDisabledReason={metadataProblem ??
            (!fields.hasMetadataFields
                ? 'No numeric metadata fields found. Index metadata on your samples to enable this strategy.'
                : undefined)}
        classBalancingDisabledReason={isSequenceCollection
            ? 'Not available for sequence collections.'
            : (classesProblem ??
              (!fields.hasAnnotationLabels
                  ? 'No annotation classes found. Add annotations to your samples to enable this strategy.'
                  : undefined))}
        metadataBalancingDisabledReason={metadataProblem ??
            (!fields.hasCategoricalMetadataFields
                ? 'No categorical metadata fields found. Index string or boolean metadata on your samples to enable this strategy.'
                : undefined)}
        subpartDiversityDisabledReason={lacksCropEmbeddings
            ? 'Not available for video and sequence collections. Subpart diversity requires annotation crop embeddings, which are only generated for images.'
            : !fields.hasCroppableAnnotationSources
              ? 'No object detection or segmentation annotation sources found. Add object detection or segmentation annotations to enable this strategy.'
              : hasSubpartDiversity
                ? 'Only one subpart diversity strategy can be added per selection.'
                : undefined}
        onAdd={actions.add}
        onMenuOpen={actions.menuOpen}
    />
</div>

{#if $instances.length > 0}
    <div class="grid gap-3">
        <Label class="text-foreground">Strategies</Label>
        {#each $instances as instance (instance.id)}
            <StrategyCard
                {instance}
                {tags}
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
