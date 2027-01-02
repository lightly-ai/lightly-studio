<script lang="ts">
    import EvaluationLeaderboard from '../EvaluationLeaderboard/EvaluationLeaderboard.svelte';
    import {
        leaderboardColumns,
        primaryMetric,
        sortByPrimaryMetric,
        type ComparableTaskType,
        type ComparedRun
    } from '../EvaluationComparison.helpers';

    interface Props {
        taskType: ComparableTaskType;
        runs: ComparedRun[];
    }

    const { taskType, runs }: Props = $props();

    const rankedRuns = $derived(sortByPrimaryMetric(runs, primaryMetric(taskType, runs)));
</script>

<section class="flex flex-col gap-3">
    <h2 class="text-base font-semibold">Leaderboard</h2>
    <EvaluationLeaderboard runs={rankedRuns} columns={leaderboardColumns(taskType)} />
</section>
