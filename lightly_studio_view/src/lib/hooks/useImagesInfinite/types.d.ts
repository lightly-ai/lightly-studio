import type {
    AnnotationsFilter,
    EvaluationMetricSortExpr,
    QueryExpr,
    ReadImagesRequest,
    SampleFilter,
    ImageSortFieldExpr
} from '#lib/api/lightly_studio_local/index.ts';
import type { DimensionBounds } from '#lib/services/loadDimensionBounds.ts';
import type { CategoricalMetadataValues, MetadataValues } from '#lib/services/types.ts';

export interface ClassifierSamples {
    positiveSampleIds: string[];
    negativeSampleIds: string[];
}

export type NormalModeFilters = Pick<
    AnnotationsFilter,
    'annotation_label_ids' | 'collection_ids' | 'include_unannotated_samples'
> &
    Pick<
        SampleFilter,
        'tag_ids' | 'sample_ids' | 'confusion_cell' | 'embedding_region' | 'named_filters'
    > & {
        dimensions?: DimensionBounds;
    };

export type ImagesInfiniteParams = {
    collection_id: string;
    priority_sample_ids?: string[];
    query_expr?: QueryExpr;
    sort_by?: ReadImagesRequest['sort_by'];
    text_embedding?: ReadImagesRequest['text_embedding'];
    metadata_values?: MetadataValues;
    categorical_metadata_values?: CategoricalMetadataValues;
} & (
    | { mode: 'normal'; filters?: NormalModeFilters }
    | { mode: 'classifier'; classifierSamples?: ClassifierSamples }
);

export type SamplesQueryKey = readonly [
    'readImagesInfinite',
    string,
    ImagesInfiniteParams['mode'],
    NormalModeFilters | ClassifierSamples | undefined,
    {
        priority_sample_ids?: string[];
        metadata_filters?: SampleFilter['metadata_filters'];
        text_embedding?: ReadImagesRequest['text_embedding'];
        query_expr?: QueryExpr;
    },
    ReadImagesRequest['sort_by']
];

export type ImageSortExpr =
    | ImageSortFieldExpr
    | ({ source: 'evaluation_metric' } & EvaluationMetricSortExpr);
