import { describe, expect, it } from 'vitest';
import type { JobView } from '$lib/api/lightly_studio_local';
import { formatJobResult, getProgressPercent, isJobRunning } from './autoLabelJob';

const RUNNING_JOB: JobView = {
    job_id: 'job-1',
    status: 'running',
    progress_current: 3,
    progress_total: 12
};

describe('isJobRunning', () => {
    it('is true until the job ends', () => {
        expect(isJobRunning(undefined)).toBe(true);
        expect(isJobRunning(RUNNING_JOB)).toBe(true);
        expect(isJobRunning({ ...RUNNING_JOB, status: 'succeeded' })).toBe(false);
        expect(isJobRunning({ ...RUNNING_JOB, status: 'failed' })).toBe(false);
    });
});

describe('getProgressPercent', () => {
    it('returns the rounded share of completed steps', () => {
        expect(getProgressPercent(RUNNING_JOB)).toBe(25);
        expect(getProgressPercent({ ...RUNNING_JOB, progress_total: null })).toBe(0);
    });
});

describe('formatJobResult', () => {
    it('summarizes the counts of the result', () => {
        const result = {
            labeled_samples: 10,
            failed_samples: 2,
            skipped_samples: 3,
            created_annotations: 40
        };

        expect(formatJobResult(result, 'sam3')).toBe(
            "Created 40 annotations on 10 samples in 'sam3'. Skipped 3 labeled samples. " +
                '2 samples failed. Run again to retry them.'
        );
    });

    it('falls back for an unknown result', () => {
        expect(formatJobResult(null, 'sam3')).toBe("Auto-labeling into 'sam3' finished.");
    });
});
