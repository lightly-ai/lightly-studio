<script module lang="ts">
    import { defineMeta } from '@storybook/addon-svelte-csf';
    import { leaderboardColumns } from '../EvaluationComparison.helpers';
    import { makeComparedRun } from '../EvaluationComparison.testHelpers';
    import EvaluationLeaderboard from './EvaluationLeaderboard.svelte';

    const detectionRuns = [
        makeComparedRun('yolo26-l', { mean_average_precision: 0.512, recall: 0.74 }),
        makeComparedRun('yolo26-m', { mean_average_precision: 0.478 }),
        makeComparedRun(
            'yolo26-s',
            { mean_average_precision: null, mean_average_precision_by_iou_threshold: null },
            { stale_since: new Date('2026-11-20T00:00:00Z') }
        )
    ];
    const segmentationRuns = [
        makeComparedRun('mask-rcnn-101', { f1: 0.71 }),
        makeComparedRun('mask-rcnn-50')
    ];
    const classificationRuns = [
        makeComparedRun('resnet-50', { accuracy: 0.91 }, { evaluation_run_configuration: {} }),
        makeComparedRun('resnet-18', { accuracy: 0.86 }, { evaluation_run_configuration: {} })
    ];

    const { Story } = defineMeta({
        title: 'Evaluation/EvaluationLeaderboard',
        component: EvaluationLeaderboard
    });
</script>

<Story
    name="Object detection"
    args={{ runs: detectionRuns, columns: leaderboardColumns('object_detection') }}
/>

<Story
    name="Instance segmentation"
    args={{ runs: segmentationRuns, columns: leaderboardColumns('instance_segmentation') }}
/>

<Story
    name="Classification"
    args={{ runs: classificationRuns, columns: leaderboardColumns('classification') }}
/>
