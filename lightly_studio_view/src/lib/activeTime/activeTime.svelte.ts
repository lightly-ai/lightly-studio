import { SvelteMap } from 'svelte/reactivity';
import { subscribeUiActivity, type UiActivityKind } from '$lib/utils';
import type { WorkflowFile, WorkflowFileParams } from '$lib/hooks';
import { sendHeartbeat } from './sendHeartbeat';

export const HEARTBEAT_INTERVAL_MS = 15_000;
// Mirrors the workflow service: it credits the gap between two heartbeats up to 60 s.
export const IDLE_CUTOFF_MS = 60_000;
const TICK_MS = 1_000;
const ACTIVE_KINDS: UiActivityKind[] = ['click', 'key', 'wheel', 'drag', 'edit', 'playback'];

export interface ActiveTimeTarget {
    params: WorkflowFileParams;
    file: WorkflowFile | undefined;
}

export interface ActiveTime {
    readonly seconds: number | undefined;
    readonly counting: boolean;
    readonly paused: boolean;
    pause(): void;
    resume(): void;
}

type SendHeartbeat = (params: WorkflowFileParams, at: number, startsSpan: boolean) => Promise<void>;

// The pause belongs to the person, not the file: it outlives a file switch and the page.
const pauseState = $state({ paused: false });

export function resumeActiveTime() {
    pauseState.paused = false;
}

const tracksTime = (file: WorkflowFile | undefined): file is WorkflowFile =>
    file !== undefined && file.can_edit && file.your_turn && file.your_role !== null;

// A refetched file includes the credited time in its saved time, so it starts a new key.
const creditKey = (file: WorkflowFile) => `${file.sample_id}:${file.your_active_seconds}`;

const creditedGap = (from: number | null, to: number) =>
    from !== null && to - from <= IDLE_CUTOFF_MS ? (to - from) / TICK_MS : 0;

export function trackActiveTime(
    getTarget: () => ActiveTimeTarget | null,
    send: SendHeartbeat = sendHeartbeat
): ActiveTime {
    let lastSentAt = $state<number | null>(null);
    let trailing = $state<ReturnType<typeof setTimeout> | null>(null);
    let now = $state(Date.now());
    const credited = new SvelteMap<string, number>();
    const file = $derived(getTarget()?.file);

    const beat = (at: number) => {
        const target = getTarget();
        if (document.hidden || !target || !tracksTime(target.file)) return;
        const key = creditKey(target.file);
        credited.set(key, (credited.get(key) ?? 0) + creditedGap(lastSentAt, at));
        const startsSpan = lastSentAt === null;
        lastSentAt = at;
        // Best effort: a lost heartbeat must not interrupt the user's work.
        send(target.params, at, startsSpan).catch((error: unknown) =>
            console.warn('Could not record active time', error)
        );
    };

    const sendTrailing = () => {
        trailing = null;
        beat(Date.now());
    };

    $effect(() =>
        subscribeUiActivity(
            ({ at }) => {
                if (pauseState.paused || document.hidden || !tracksTime(getTarget()?.file)) return;
                if (lastSentAt === null || at - lastSentAt >= HEARTBEAT_INTERVAL_MS) {
                    beat(at);
                } else {
                    trailing ??= setTimeout(sendTrailing, lastSentAt + HEARTBEAT_INTERVAL_MS - at);
                }
                now = at;
            },
            { kinds: ACTIVE_KINDS }
        )
    );

    $effect(() => {
        if (trailing === null) return;
        const ticker = setInterval(() => (now = Date.now()), TICK_MS);
        return () => clearInterval(ticker);
    });

    $effect(() => () => {
        if (trailing !== null) clearTimeout(trailing);
    });

    return {
        get seconds() {
            if (!tracksTime(file)) return undefined;
            const saved = credited.get(creditKey(file)) ?? 0;
            const pending = trailing !== null && lastSentAt !== null ? now - lastSentAt : 0;
            return file.your_active_seconds + saved + Math.floor(pending / TICK_MS);
        },
        get counting() {
            return tracksTime(file) && trailing !== null;
        },
        get paused() {
            return pauseState.paused;
        },
        pause() {
            if (trailing !== null) {
                clearTimeout(trailing);
                sendTrailing();
            }
            lastSentAt = null;
            pauseState.paused = true;
        },
        resume: resumeActiveTime
    };
}
