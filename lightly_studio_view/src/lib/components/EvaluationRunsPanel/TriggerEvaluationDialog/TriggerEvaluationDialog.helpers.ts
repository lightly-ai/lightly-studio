import type { CreateEvaluationRunData, TagView } from '$lib/api/lightly_studio_local/types.gen';

type EvaluationRunRequest = CreateEvaluationRunData['body'];
export type EvaluationTaskType = EvaluationRunRequest['task_type'];
/** A tag that selects the images of a run. */
export type ScopeTag = Pick<TagView, 'tag_id' | 'name'>;
type MatchingTaskType = Extract<EvaluationTaskType, 'object_detection' | 'instance_segmentation'>;
type MatchingEvaluationRunRequest = Extract<EvaluationRunRequest, { task_type: MatchingTaskType }>;

interface BuildEvaluationRunBodyParams {
    taskType: EvaluationTaskType;
    gtSource: string;
    predSource: string;
    collectionId: string;
    iouThreshold: number;
    classwise: boolean;
    computeAveragePrecision: boolean;
    /** Tags that select the evaluated images. Empty means all images. */
    scopeTags: ScopeTag[];
    /** Run name. When empty/omitted, an auto-generated default is used. */
    name?: string;
    /** Reference time for the auto-generated name. Defaults to now. */
    now?: Date;
}

const pad = (value: number): string => String(value).padStart(2, '0');

/**
 * Default run name using the browser's LOCAL time, e.g.
 * "object_detection 2026-06-24 10:15:33".
 *
 * Generated client-side (rather than letting the backend default to UTC) so the
 * timestamp in the name matches the localized `created_at` shown in the panel.
 */
export const defaultEvaluationRunName = (
    taskType: EvaluationTaskType,
    now: Date = new Date(),
    scopeTagNames: string[] = []
): string => {
    const stamp =
        `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ` +
        `${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
    const scope = scopeTagNames.length > 0 ? ` · ${scopeTagNames.join(', ')}` : '';
    return `${taskType}${scope} ${stamp}`;
};

/** Whether the task matches predictions to ground truth by IoU and class. */
export const hasMatchingSettings = (taskType: EvaluationTaskType): taskType is MatchingTaskType =>
    taskType === 'object_detection' || taskType === 'instance_segmentation';

/** Whether the request carries the IoU threshold and class-wise config. */
export const isMatchingRequest = (
    body: EvaluationRunRequest
): body is MatchingEvaluationRunRequest => hasMatchingSettings(body.task_type);

/**
 * Build the request body for triggering an evaluation run.
 *
 * Without scope tags no filter is sent, so the run evaluates the full dataset. Object-detection
 * and instance-segmentation runs carry the IoU threshold and class-wise config, and
 * object-detection runs also carry the average precision config. The other tasks have no
 * task-specific config. The provided name is used, or a local-time default.
 */
export const buildEvaluationRunBody = (
    params: BuildEvaluationRunBodyParams
): EvaluationRunRequest => {
    const base = {
        gt_annotation_source: params.gtSource,
        pred_annotation_source: params.predSource,
        collection_id: params.collectionId,
        name:
            params.name?.trim() ||
            defaultEvaluationRunName(
                params.taskType,
                params.now,
                params.scopeTags.map((tag) => tag.name)
            ),
        ...(params.scopeTags.length > 0 && {
            filter: { sample_filter: { tag_ids: params.scopeTags.map((tag) => tag.tag_id) } }
        })
    };
    if (hasMatchingSettings(params.taskType)) {
        return {
            ...base,
            task_type: params.taskType,
            config: {
                iou_threshold: params.iouThreshold,
                classwise: params.classwise,
                ...(params.taskType === 'object_detection' && {
                    compute_average_precision: params.computeAveragePrecision
                })
            }
        };
    }
    return { ...base, task_type: params.taskType };
};

/** Whether the current selection can be submitted. */
export const canSubmitEvaluation = (params: {
    gtSource: string | undefined;
    predSource: string | undefined;
    isSubmitting: boolean;
}): boolean =>
    !!params.gtSource &&
    !!params.predSource &&
    params.gtSource !== params.predSource &&
    !params.isSubmitting;

/** Annotation type each evaluation task requires its sources to contain. */
const TASK_TO_ANNOTATION_TYPE: Record<EvaluationTaskType, string> = {
    object_detection: 'object_detection',
    classification: 'classification',
    instance_segmentation: 'segmentation_mask',
    semantic_segmentation: 'segmentation_mask'
};

/**
 * Whether an annotation source can be used for the given evaluation task.
 *
 * Mirrors the backend validator: every annotation in the source must be of the
 * task's expected type (and the source must contain at least one annotation).
 */
export const sourceMatchesTask = (
    annotationTypes: string[],
    taskType: EvaluationTaskType
): boolean => {
    const expected = TASK_TO_ANNOTATION_TYPE[taskType];
    return annotationTypes.length > 0 && annotationTypes.every((type) => type === expected);
};
