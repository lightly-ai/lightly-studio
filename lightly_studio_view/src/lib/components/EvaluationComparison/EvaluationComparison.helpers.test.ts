import { describe, expect, it } from 'vitest';
import {
    bestIndices,
    formatMetricValue,
    leaderboardColumns,
    leaderboardValue,
    matchingSummary,
    primaryMetric,
    sortByPrimaryMetric,
    validateSelection
} from './EvaluationComparison.helpers';
import { makeComparedRun, makeMetricsView, makeRun } from './EvaluationComparison.testHelpers';

describe('validateSelection', () => {
    it('needs at least two runs', () => {
        expect(validateSelection([])).toBe('too_few_runs');
        expect(validateSelection([makeRun()])).toBe('too_few_runs');
    });

    it('rejects runs of different task types', () => {
        expect(
            validateSelection([makeRun(), makeRun({ id: 'run-2', task_type: 'classification' })])
        ).toBe('mixed_task_types');
    });

    it('rejects semantic segmentation runs', () => {
        const semantic = makeRun({ task_type: 'semantic_segmentation' });
        expect(validateSelection([semantic, { ...semantic, id: 'run-2' }])).toBe(
            'unsupported_task_type'
        );
    });

    it('accepts two runs of a comparable task type', () => {
        expect(validateSelection([makeRun(), makeRun({ id: 'run-2' })])).toBeNull();
    });
});

describe('leaderboardColumns', () => {
    it.each([
        ['object_detection', ['map', 'map50', 'map75', 'precision', 'recall', 'f1']],
        ['instance_segmentation', ['precision', 'recall', 'f1']],
        ['classification', ['accuracy']]
    ] as const)('returns the columns for %s', (taskType, columns) => {
        expect(leaderboardColumns(taskType)).toEqual(columns);
    });
});

describe('leaderboardValue', () => {
    it('reads mAP at the 0.5 and 0.75 IoU thresholds', () => {
        const metrics = makeMetricsView('run-1');
        expect(leaderboardValue(metrics, 'map')).toBe(0.4);
        expect(leaderboardValue(metrics, 'map50')).toBe(0.8);
        expect(leaderboardValue(metrics, 'map75')).toBe(0.3);
        expect(leaderboardValue(metrics, 'f1')).toBe(0.65);
    });

    it('returns null for a run without average precision', () => {
        const metrics = makeMetricsView('run-1', {
            mean_average_precision: null,
            mean_average_precision_by_iou_threshold: null
        });
        expect(leaderboardValue(metrics, 'map')).toBeNull();
        expect(leaderboardValue(metrics, 'map50')).toBeNull();
        expect(leaderboardValue(metrics, 'accuracy')).toBeNull();
    });
});

describe('primaryMetric', () => {
    const withoutAveragePrecision = { mean_average_precision: null };

    it('ranks object detection by mAP when a run has it', () => {
        const runs = [makeComparedRun('a', withoutAveragePrecision), makeComparedRun('b')];
        expect(primaryMetric('object_detection', runs)).toBe('map');
    });

    it('ranks object detection by F1 when no run has mAP', () => {
        const runs = [makeComparedRun('a', withoutAveragePrecision)];
        expect(primaryMetric('object_detection', runs)).toBe('f1');
    });

    it('ranks instance segmentation by F1 and classification by accuracy', () => {
        expect(primaryMetric('instance_segmentation', [])).toBe('f1');
        expect(primaryMetric('classification', [])).toBe('accuracy');
    });
});

describe('sortByPrimaryMetric', () => {
    it('sorts descending and puts missing values last', () => {
        const low = makeComparedRun('low', { mean_average_precision: 0.2 });
        const missing = makeComparedRun('missing', { mean_average_precision: null });
        const high = makeComparedRun('high', { mean_average_precision: 0.9 });

        const sorted = sortByPrimaryMetric([low, missing, high], 'map');

        expect(sorted.map((entry) => entry.run.id)).toEqual(['high', 'low', 'missing']);
    });
});

describe('bestIndices', () => {
    it('returns every index that ties for the best value', () => {
        expect(bestIndices([0.5, null, 0.5, 0.2])).toEqual([0, 2]);
    });

    it('returns no index when every value is missing', () => {
        expect(bestIndices([null, null])).toEqual([]);
    });
});

describe('formatMetricValue', () => {
    it('shows three decimals, or a dash for a missing value', () => {
        expect(formatMetricValue(0.51234)).toBe('0.512');
        expect(formatMetricValue(null)).toBe('—');
    });
});

describe('matchingSummary', () => {
    it('describes the IoU threshold and the class matching of a run', () => {
        expect(matchingSummary(makeRun())).toBe('IoU 0.50 · Same class only');
        expect(
            matchingSummary(
                makeRun({ evaluation_run_configuration: { iou_threshold: 0.7, classwise: false } })
            )
        ).toBe('IoU 0.70 · Any class');
    });

    it('returns null for a run without matching settings', () => {
        expect(matchingSummary(makeRun({ evaluation_run_configuration: {} }))).toBeNull();
    });
});
