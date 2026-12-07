import { writable } from 'svelte/store';
import type { ActiveAutoLabelJob } from '../autoLabelJob';

const STORAGE_KEY = 'lightly-studio-auto-label-job';

// The job state lives in the server memory, so the job ID survives a page reload only
const activeJob = writable<ActiveAutoLabelJob | null>(readStoredJob());
activeJob.subscribe(storeJob);

export function useAutoLabelJob() {
    return {
        activeJob,
        setActiveJob: (job: ActiveAutoLabelJob) => activeJob.set(job),
        clearActiveJob: () => activeJob.set(null)
    };
}

function readStoredJob(): ActiveAutoLabelJob | null {
    if (typeof localStorage === 'undefined') return null;
    try {
        const stored = localStorage.getItem(STORAGE_KEY);
        return stored ? (JSON.parse(stored) as ActiveAutoLabelJob) : null;
    } catch {
        return null;
    }
}

function storeJob(job: ActiveAutoLabelJob | null): void {
    if (typeof localStorage === 'undefined') return;
    if (job) localStorage.setItem(STORAGE_KEY, JSON.stringify(job));
    else localStorage.removeItem(STORAGE_KEY);
}
