import type { JobView } from '$lib/api/lightly_studio_local';

export interface ActiveAutoLabelJob {
    jobId: string;
    collectionId: string;
    annotationSource: string;
}

interface AutoLabelJobResult {
    labeled_samples: number;
    failed_samples: number;
    skipped_samples: number;
    created_annotations: number;
}

export function isJobRunning(job: JobView | undefined): boolean {
    return job === undefined || job.status === 'queued' || job.status === 'running';
}

export function getProgressPercent(job: JobView | undefined): number {
    const total = job?.progress_total;
    if (!job || !total) return 0;
    return Math.round((100 * (job.progress_current ?? 0)) / total);
}

export function formatJobResult(result: unknown, annotationSource: string): string {
    if (!isAutoLabelJobResult(result)) return `Auto-labeling into '${annotationSource}' finished.`;
    const parts = [
        `Created ${result.created_annotations} annotations on ${result.labeled_samples} samples in '${annotationSource}'.`
    ];
    if (result.skipped_samples > 0)
        parts.push(`Skipped ${result.skipped_samples} labeled samples.`);
    if (result.failed_samples > 0)
        parts.push(`${result.failed_samples} samples failed. Run again to retry them.`);
    return parts.join(' ');
}

function isAutoLabelJobResult(result: unknown): result is AutoLabelJobResult {
    if (typeof result !== 'object' || result === null) return false;
    const keys: (keyof AutoLabelJobResult)[] = [
        'labeled_samples',
        'failed_samples',
        'skipped_samples',
        'created_annotations'
    ];
    return keys.every((key) => typeof (result as Record<string, unknown>)[key] === 'number');
}
