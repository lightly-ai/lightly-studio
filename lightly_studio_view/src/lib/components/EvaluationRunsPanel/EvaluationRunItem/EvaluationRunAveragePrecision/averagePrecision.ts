import type { ClassMetrics, EvaluationMetrics } from '$lib/api/lightly_studio_local/types.gen';

/** The IoU thresholds of the mAP values in the summary, after the COCO mAP. */
export const SUMMARY_IOU_THRESHOLDS = [0.5, 0.75];

/** Whether the run stored average precision. Only those runs have a mAP. */
export const hasAveragePrecision = (configuration: Record<string, unknown>): boolean =>
    configuration.compute_average_precision === true;

export const formatAveragePrecision = (value: number | null | undefined): string =>
    value === null || value === undefined ? '–' : value.toFixed(3);

/** The mAP at one IoU threshold. The JSON keys of the thresholds are strings such as "0.5". */
export const meanAveragePrecisionAtIou = (
    metrics: Pick<EvaluationMetrics, 'mean_average_precision_by_iou_threshold'>,
    iouThreshold: number
): number | undefined => metrics.mean_average_precision_by_iou_threshold?.[String(iouThreshold)];

/** The classes with an average precision, the best first. */
export const classesByAveragePrecision = (
    perClass: Pick<ClassMetrics, 'label' | 'average_precision'>[]
): { label: string; averagePrecision: number }[] =>
    perClass
        .flatMap((metrics) =>
            typeof metrics.average_precision === 'number'
                ? [{ label: metrics.label, averagePrecision: metrics.average_precision }]
                : []
        )
        .sort((a, b) => b.averagePrecision - a.averagePrecision);
