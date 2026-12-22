import { croppableAnnotationSources } from '../croppableAnnotationSources';
import { createQuery } from '@tanstack/svelte-query';
import { getMetadataInfoOptions } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import {
    useAnnotationCollections,
    useAnnotationLabels,
    useCategoricalMetadataDistribution
} from '#lib/hooks/index.ts';

export function useStrategyFields(getCollectionId: () => string) {
    const annotationLabelsQuery = useAnnotationLabels(() => ({ collectionId: getCollectionId() }));
    const annotationCollectionsQuery = useAnnotationCollections(() => ({
        collectionId: getCollectionId()
    }));
    const metadata = createQuery(() =>
        getMetadataInfoOptions({ path: { collection_id: getCollectionId() } })
    );
    const metadataInfoValue = $derived(metadata.isSuccess ? metadata.data : []);
    const metadataFieldNames = $derived(
        metadataInfoValue
            .filter((i) => i.type === 'integer' || i.type === 'float')
            .map((i) => i.name)
    );
    const hasMetadataFields = $derived(metadataFieldNames.length > 0);
    const categoricalMetadataFieldNames = $derived(
        metadataInfoValue
            .filter((i) => i.type === 'string' || i.type === 'boolean')
            .map((i) => i.name)
    );
    const hasCategoricalMetadataFields = $derived(categoricalMetadataFieldNames.length > 0);
    const annotationLabels = $derived(
        (annotationLabelsQuery.isError ? [] : (annotationLabelsQuery.data ?? [])).map(
            (l) => l.annotation_label_name
        )
    );
    const hasAnnotationLabels = $derived(annotationLabels.length > 0);
    const annotationSourceOptions = $derived(
        (annotationCollectionsQuery.data ?? []).map((c) => ({ id: c.collection_id, name: c.name }))
    );
    const croppableAnnotationSourceOptions = $derived(
        croppableAnnotationSources(annotationCollectionsQuery.data)
    );
    const hasCroppableAnnotationSources = $derived(croppableAnnotationSourceOptions.length > 0);

    return {
        get sourcesStatus() {
            return annotationCollectionsQuery.status;
        },
        get metadataStatus() {
            return metadata.status;
        },
        get labelsStatus() {
            return annotationLabelsQuery.status;
        },
        get metadataFieldNames() {
            return metadataFieldNames;
        },
        get hasMetadataFields() {
            return hasMetadataFields;
        },
        get categoricalMetadataFieldNames() {
            return categoricalMetadataFieldNames;
        },
        get hasCategoricalMetadataFields() {
            return hasCategoricalMetadataFields;
        },
        get annotationLabels() {
            return annotationLabels;
        },
        get hasAnnotationLabels() {
            return hasAnnotationLabels;
        },
        get annotationSourceOptions() {
            return annotationSourceOptions;
        },
        get croppableAnnotationSourceOptions() {
            return croppableAnnotationSourceOptions;
        },
        get hasCroppableAnnotationSources() {
            return hasCroppableAnnotationSources;
        }
    };
}

export function useStrategyOptions(getCollectionId: () => string) {
    const fields = useStrategyFields(getCollectionId);
    const categoricalMetadataQuery = useCategoricalMetadataDistribution(() => ({
        collectionId: getCollectionId()
    }));
    // Only concrete values are selectable targets; the "missing" and "other"
    // buckets are aggregates, not metadata values the backend can balance on.
    const metadataValuesByKey = $derived(
        Object.fromEntries(
            Object.entries(categoricalMetadataQuery.data ?? {}).map(([key, buckets]) => [
                key,
                buckets.filter((b) => b.kind === 'value').map((b) => String(b.value))
            ])
        )
    );
    return {
        fields,
        get metadataValuesByKey() {
            return metadataValuesByKey;
        }
    };
}
