import {
    isStrategyInstanceValid,
    type StrategyInstance,
    type StrategySummaryTag
} from '$lib/hooks/useStrategyBuilder';
import type { useStrategyFields } from '../../useSamplingCombinationDialog/useStrategyOptions.svelte';

type Fields = ReturnType<typeof useStrategyFields>;

function hasSource(sources: Fields['annotationSourceOptions'], id: string) {
    return !id || sources.some((source) => source.id === id);
}

function available(instance: StrategyInstance, fields: Fields, tags: StrategySummaryTag[]) {
    switch (instance.type) {
        case 'similarity':
            return tags.some((tag) => tag.tag_id === instance.params.query_tag_id);
        case 'metadata_weighting':
            return fields.metadataFieldNames.includes(instance.params.metadata_key);
        case 'metadata_balancing':
            return fields.categoricalMetadataFieldNames.includes(instance.params.metadata_key);
        case 'class_balancing':
            return (
                fields.hasAnnotationLabels &&
                hasSource(fields.annotationSourceOptions, instance.params.annotation_source_id)
            );
        case 'subpart_diversity':
            return (
                fields.hasCroppableAnnotationSources &&
                hasSource(
                    fields.croppableAnnotationSourceOptions,
                    instance.params.annotation_source_id
                )
            );
        default:
            return true;
    }
}

export function validCombination(
    strategies: StrategyInstance[],
    fields: Fields,
    tags: StrategySummaryTag[]
) {
    return (
        strategies.length > 0 &&
        strategies.every(
            (instance) => isStrategyInstanceValid(instance) && available(instance, fields, tags)
        )
    );
}

export function hasMaximum(strategies: StrategyInstance[]) {
    return strategies.some(({ type }) => type === 'deduplication');
}

export function exampleTagIds(strategies: StrategyInstance[]) {
    return [
        ...new Set(
            strategies.flatMap((instance) =>
                instance.type === 'similarity' ? [instance.params.query_tag_id] : []
            )
        )
    ];
}

export function numericFieldNames(strategies: StrategyInstance[]) {
    return [
        ...new Set(
            strategies.flatMap((instance) =>
                instance.type === 'metadata_weighting' ? [instance.params.metadata_key] : []
            )
        )
    ];
}
