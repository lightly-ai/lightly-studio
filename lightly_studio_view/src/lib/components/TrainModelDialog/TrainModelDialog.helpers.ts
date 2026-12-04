import type { TrainingModelName, TrainingRunView } from '$lib/api/lightly_studio_local/types.gen';

type TrainingRunStatus = TrainingRunView['status'];

const ACTIVE_STATUSES: TrainingRunStatus[] = ['training', 'predicting', 'ingesting', 'evaluating'];

export const STATUS_LABELS: Record<TrainingRunStatus, string> = {
    training: 'Training',
    predicting: 'Predicting on all images',
    ingesting: 'Adding predictions',
    evaluating: 'Evaluating on the val tag',
    completed: 'Completed',
    failed: 'Failed',
    cancelled: 'Cancelled'
};

export const DEFAULT_TRAINING_STEPS = 100;

export const MODEL_LABELS: Record<TrainingModelName, string> = {
    'picodet-s-coco': 'PicoDet-S',
    'ltdetrv2-s-coco': 'LT-DETRv2-S'
};

export const DEFAULT_TRAINING_MODEL: TrainingModelName = 'picodet-s-coco';

export const isTrainingModelName = (value: string): value is TrainingModelName =>
    Object.hasOwn(MODEL_LABELS, value);

export const isActiveRun = (run: Pick<TrainingRunView, 'status'> | undefined): boolean =>
    !!run && ACTIVE_STATUSES.includes(run.status);

export const progressPercent = (
    run: Pick<TrainingRunView, 'current_step' | 'total_steps'>
): number | null => {
    if (!run.current_step || !run.total_steps) return null;
    return Math.min(100, Math.round((100 * run.current_step) / run.total_steps));
};

interface CanStartTrainingParams {
    trainTagId?: string;
    /** Optional. Without a val tag, the run has no validation and no evaluation. */
    valTagId?: string;
    gtSourceId?: string;
    steps: number;
    isStarting: boolean;
}

export const canStartTraining = (params: CanStartTrainingParams): boolean =>
    !!params.trainTagId &&
    params.trainTagId !== params.valTagId &&
    !!params.gtSourceId &&
    Number.isInteger(params.steps) &&
    params.steps >= 1 &&
    !params.isStarting;
