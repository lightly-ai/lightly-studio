import { getAdjacentSamplesOptions } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { createQuery } from '@tanstack/svelte-query';

import type {
    AnnotationEvaluationMetricSortExpr,
    AnnotationsFilter,
    ImageFilter,
    McapSequenceFilter,
    SampleType,
    VideoFilter,
    VideoFrameAdjacentFilter,
    VideoSortFieldExpr
} from '#lib/api/lightly_studio_local/index.ts';
import type { ImageSortExpr } from '../useImagesInfinite/types';

export type AdjacentSamplesRequestBody =
    | {
          sample_type: Extract<SampleType, 'image'>;
          collection_id: string;
          filters?: ({ filter_type: 'image' } & ImageFilter) | null;
          text_embedding?: number[];
          sort_by?: ImageSortExpr[] | null;
      }
    | {
          sample_type: Extract<SampleType, 'video'>;
          collection_id: string;
          filters?: ({ filter_type: 'video' } & VideoFilter) | null;
          text_embedding?: number[];
          sort_by?: VideoSortFieldExpr[] | null;
      }
    | {
          sample_type: Extract<SampleType, 'video_frame'>;
          collection_id: string;
          filters?: ({ filter_type: 'video_frame_adjacent' } & VideoFrameAdjacentFilter) | null;
      }
    | {
          sample_type: Extract<SampleType, 'annotation'>;
          collection_id: string;
          filters?: ({ filter_type: 'annotations' } & AnnotationsFilter) | null;
          annotation_sort_by?: AnnotationEvaluationMetricSortExpr;
      }
    | {
          sample_type: Extract<SampleType, 'sequence'>;
          collection_id: string;
          filters?: ({ filter_type: 'mcap_sequence' } & McapSequenceFilter) | null;
          text_embedding?: number[];
      };

type AdjacentSamplesParams = {
    sampleId: string;
    body: AdjacentSamplesRequestBody;
    /** Set to false to prevent the query from fetching. Default: true. */
    enabled?: boolean;
};

export const useAdjacentSamples = (getParams: () => AdjacentSamplesParams) => {
    const query = createQuery(() => {
        const { sampleId, body, enabled = true } = getParams();
        return { ...getAdjacentSamplesOptions({ path: { sample_id: sampleId }, body }), enabled };
    });

    return { query };
};
