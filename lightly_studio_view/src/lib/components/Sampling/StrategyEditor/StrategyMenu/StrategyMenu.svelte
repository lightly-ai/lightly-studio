<script lang="ts">
    import type { QueryStatus } from '@tanstack/svelte-query';
    import type { StrategyInstance, StrategyType } from '$lib/hooks/useStrategyBuilder';
    import AddStrategyButton from '../../AddStrategyButton.svelte';
    import type { useStrategyFields } from '../../useSamplingCombinationDialog/useStrategyOptions.svelte';

    interface Props {
        fields: ReturnType<typeof useStrategyFields>;
        instances: StrategyInstance[];
        hasTags: boolean;
        tagStatus: QueryStatus;
        isVideoCollection: boolean;
        isSequenceCollection: boolean;
        onAdd: (type: StrategyType) => void;
        onMenuOpen: () => void;
    }
    const {
        fields,
        instances,
        hasTags,
        tagStatus,
        isVideoCollection,
        isSequenceCollection,
        onAdd,
        onMenuOpen
    }: Props = $props();
    const lacksCropEmbeddings = $derived(isVideoCollection || isSequenceCollection);
    function loadingProblem(status: QueryStatus, subject: string) {
        if (status === 'pending') return `Loading ${subject}…`;
        if (status === 'error') return `Could not load ${subject}.`;
    }
    const tagsProblem = $derived(loadingProblem(tagStatus, 'example tags'));
    const sourcesProblem = $derived(loadingProblem(fields.sourcesStatus, 'annotation sources'));
    const metadataProblem = $derived(loadingProblem(fields.metadataStatus, 'metadata fields'));
    const classesProblem = $derived(loadingProblem(fields.labelsStatus, 'annotation classes'));

    const hasDiversity = $derived(instances.some((i) => i.type === 'diversity'));
    const hasDeduplication = $derived(instances.some((i) => i.type === 'deduplication'));
    const hasSubpartDiversity = $derived(instances.some((i) => i.type === 'subpart_diversity'));
    const similarityDisabledReason = $derived(
        isVideoCollection
            ? 'Not available for video collections. Similarity selection requires image embeddings.'
            : (tagsProblem ??
                  (!hasTags
                      ? 'No sample tags in this collection. Create a sample tag first to use as the similarity reference.'
                      : undefined))
    );
    const subpartDiversityDisabledReason = $derived(
        lacksCropEmbeddings
            ? 'Not available for video and sequence collections. Subpart diversity requires annotation crop embeddings, which are only generated for images.'
            : (sourcesProblem ??
                  (!fields.hasCroppableAnnotationSources
                      ? 'No object detection or segmentation annotation sources found. Add object detection or segmentation annotations to enable this strategy.'
                      : hasSubpartDiversity
                        ? 'Only one subpart diversity strategy can be added per selection.'
                        : undefined))
    );
</script>

<div class="w-full">
    <AddStrategyButton
        diversityDisabledReason={hasDiversity
            ? 'Only one diversity strategy can be added per selection.'
            : undefined}
        deduplicationDisabledReason={hasDeduplication
            ? 'Only one deduplication strategy can be added per selection.'
            : undefined}
        {similarityDisabledReason}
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
        {subpartDiversityDisabledReason}
        {onAdd}
        {onMenuOpen}
    />
</div>
