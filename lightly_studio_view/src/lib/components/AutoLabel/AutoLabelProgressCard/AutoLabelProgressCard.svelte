<script lang="ts">
    import { createQuery } from '@tanstack/svelte-query';
    import { toast } from 'svelte-sonner';
    import { v1ReadJobOptions } from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
    import { useInvalidateAnnotationSourceQueries } from '$lib/hooks/useInvalidateAnnotationSourceQueries';
    import {
        formatJobResult,
        getProgressPercent,
        isJobRunning,
        type ActiveAutoLabelJob
    } from '../autoLabelJob';

    interface Props {
        job: ActiveAutoLabelJob;
        onDone: () => void;
    }

    const POLL_INTERVAL_MS = 1000;

    let { job, onDone }: Props = $props();
    const invalidateAnnotationSourceQueries = useInvalidateAnnotationSourceQueries();
    const jobQuery = createQuery(() => ({
        ...v1ReadJobOptions({ path: { job_id: job.jobId } }),
        refetchInterval: (query) => (isJobRunning(query.state.data) ? POLL_INTERVAL_MS : false),
        retry: 1
    }));
    const percent = $derived(getProgressPercent(jobQuery.data));

    $effect(() => {
        const jobView = jobQuery.data;
        if (jobQuery.isError) {
            // The server keeps jobs in memory, so a restart forgets them
            toast.error('The auto-labeling job is not available anymore.');
            onDone();
            return;
        }
        if (isJobRunning(jobView)) return;
        if (jobView?.status === 'succeeded') {
            invalidateAnnotationSourceQueries(job.collectionId);
            toast.success(formatJobResult(jobView.result, job.annotationSource));
        } else {
            toast.error(`Auto-labeling failed: ${jobView?.error ?? 'unknown error'}`);
        }
        onDone();
    });
</script>

<div
    class="fixed bottom-4 right-4 z-50 w-72 rounded-md border bg-background p-3 shadow-lg"
    role="status"
    data-testid="auto-label-progress"
>
    <p class="truncate text-sm font-medium">Auto-labeling · {job.annotationSource}</p>
    <div class="mt-2 h-2 overflow-hidden rounded bg-secondary">
        <div class="h-2 bg-primary transition-all" style:width="{percent}%"></div>
    </div>
    <p class="mt-1 text-xs text-muted-foreground">
        {jobQuery.data?.progress_current ?? 0} / {jobQuery.data?.progress_total ?? '…'} samples
    </p>
</div>
