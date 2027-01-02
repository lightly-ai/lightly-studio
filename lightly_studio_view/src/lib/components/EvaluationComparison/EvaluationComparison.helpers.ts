import type {
    EvaluationMetrics,
    EvaluationRunMetricsView,
    EvaluationRunView
} from '#lib/api/lightly_studio_local/index.ts';

export type ComparableTaskType = 'object_detection' | 'instance_segmentation' | 'classification';
export type LeaderboardMetric =
    | 'map'
    | 'map50'
    | 'map75'
    | 'precision'
    | 'recall'
    | 'f1'
    | 'accuracy';
export type SelectionProblem = 'too_few_runs' | 'mixed_task_types' | 'unsupported_task_type';

export interface ComparedRun {
    run: EvaluationRunView;
    metrics: EvaluationRunMetricsView;
}

const COMPARABLE_TASK_TYPES: readonly string[] = [
    'object_detection',
    'instance_segmentation',
    'classification'
];
const MINIMUM_RUN_COUNT = 2;
const METRIC_DECIMALS = 3;
const IOU_DECIMALS = 2;
const MISSING_VALUE = '—';
const IOU_THRESHOLD_50 = '0.5';
const IOU_THRESHOLD_75 = '0.75';

export const LEADERBOARD_METRIC_LABELS: Record<LeaderboardMetric, string> = {
    map: 'mAP',
    map50: 'mAP@50',
    map75: 'mAP@75',
    precision: 'Precision',
    recall: 'Recall',
    f1: 'F1',
    accuracy: 'Accuracy'
};

export const SELECTION_PROBLEM_MESSAGES: Record<SelectionProblem, string> = {
    too_few_runs: 'Select at least two evaluation runs to compare.',
    mixed_task_types: 'Select runs of the same task type.',
    unsupported_task_type: 'Semantic segmentation runs have no metrics to compare.'
};

/** Metrics that need a run with average precision. */
export const AVERAGE_PRECISION_METRICS: readonly LeaderboardMetric[] = ['map', 'map50', 'map75'];

export const formatMetricValue = (value: number | null): string =>
    value === null ? MISSING_VALUE : value.toFixed(METRIC_DECIMALS);

export const isComparableTaskType = (taskType: string): taskType is ComparableTaskType =>
    COMPARABLE_TASK_TYPES.includes(taskType);

export const validateSelection = (runs: EvaluationRunView[]): SelectionProblem | null => {
    if (runs.length < MINIMUM_RUN_COUNT) return 'too_few_runs';
    const taskTypes = new Set(runs.map((run) => run.task_type));
    if (taskTypes.size > 1) return 'mixed_task_types';
    if (!isComparableTaskType(runs[0].task_type)) return 'unsupported_task_type';
    return null;
};

export const leaderboardColumns = (taskType: ComparableTaskType): LeaderboardMetric[] => {
    switch (taskType) {
        case 'object_detection':
            return ['map', 'map50', 'map75', 'precision', 'recall', 'f1'];
        case 'instance_segmentation':
            return ['precision', 'recall', 'f1'];
        case 'classification':
            // Micro precision, recall and F1 equal accuracy with one label for each image.
            return ['accuracy'];
    }
};

export const leaderboardValue = (
    view: EvaluationRunMetricsView,
    metric: LeaderboardMetric
): number | null => {
    const { metrics } = view;
    switch (metric) {
        case 'map':
            return metrics.mean_average_precision ?? null;
        case 'map50':
            return mapAtThreshold(metrics, IOU_THRESHOLD_50);
        case 'map75':
            return mapAtThreshold(metrics, IOU_THRESHOLD_75);
        case 'accuracy':
            return metrics.accuracy;
        default:
            return metrics[metric];
    }
};

export const primaryMetric = (
    taskType: ComparableTaskType,
    runs: ComparedRun[]
): LeaderboardMetric => {
    if (taskType === 'classification') return 'accuracy';
    if (taskType === 'instance_segmentation') return 'f1';
    const anyRunHasMap = runs.some((entry) => leaderboardValue(entry.metrics, 'map') !== null);
    return anyRunHasMap ? 'map' : 'f1';
};

/** Sorts the runs by the metric, best first. A run without a value comes last. */
export const sortByPrimaryMetric = (
    runs: ComparedRun[],
    metric: LeaderboardMetric
): ComparedRun[] =>
    [...runs].sort((first, second) => {
        const firstValue = leaderboardValue(first.metrics, metric) ?? -Infinity;
        const secondValue = leaderboardValue(second.metrics, metric) ?? -Infinity;
        return secondValue - firstValue;
    });

export const bestIndices = (values: (number | null)[]): number[] => {
    const presentValues = values.filter((value): value is number => value !== null);
    if (presentValues.length === 0) return [];
    const best = Math.max(...presentValues);
    return values.flatMap((value, index) => (value === best ? [index] : []));
};

/** Describes the IoU threshold and class matching of a run, or null without them. */
export const matchingSummary = (
    configuration: EvaluationRunView['evaluation_run_configuration']
): string | null => {
    const iouThreshold = configuration.iou_threshold;
    if (typeof iouThreshold !== 'number') return null;
    const classMatching = configuration.classwise === false ? 'Any class' : 'Same class only';
    return `IoU ${iouThreshold.toFixed(IOU_DECIMALS)} · ${classMatching}`;
};

const mapAtThreshold = (metrics: EvaluationMetrics, threshold: string): number | null =>
    metrics.mean_average_precision_by_iou_threshold?.[threshold] ?? null;
