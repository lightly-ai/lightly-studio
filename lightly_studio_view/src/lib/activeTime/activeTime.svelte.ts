import { subscribeUiActivity, type UiActivityKind } from '$lib/utils';
import type { WorkflowFile, WorkflowFileParams } from '$lib/hooks';
import { sendHeartbeat } from './sendHeartbeat';

// The workflow service counts gaps up to 60 s between heartbeats as active.
export const HEARTBEAT_INTERVAL_MS = 15_000;
export const IDLE_CUTOFF_MS = 60_000;
const ACTIVE_KINDS: UiActivityKind[] = ['click', 'key', 'wheel', 'drag', 'edit', 'playback'];

export interface ActiveTimeTarget {
    params: WorkflowFileParams;
    file: WorkflowFile | undefined;
}

export interface ActiveTime {
    /** The user's time on the file: saved plus live. Undefined off their turn. */
    readonly seconds: number | undefined;
}

type SendHeartbeat = (params: WorkflowFileParams, at: number) => Promise<void>;

const isYourTurn = (file: WorkflowFile | undefined): file is WorkflowFile =>
    file !== undefined && file.your_turn && file.your_role !== null;

export function trackActiveTime(
    getTarget: () => ActiveTimeTarget | null,
    send: SendHeartbeat = sendHeartbeat
): ActiveTime {
    let lastSentAt: number | null = null;
    let lastActiveAt: number | null = null;
    let liveSeconds = $state(0);
    const file = $derived(getTarget()?.file);
    const savedKey = $derived(file && `${file.sample_id}:${file.your_active_seconds}`);

    $effect.pre(() => {
        void savedKey;
        liveSeconds = 0;
    });

    $effect(() => {
        if (!isYourTurn(file)) return;
        const ticker = setInterval(() => {
            if (document.hidden || lastActiveAt === null) return;
            if (Date.now() - lastActiveAt > IDLE_CUTOFF_MS) return;
            liveSeconds += 1;
        }, 1_000);
        return () => clearInterval(ticker);
    });

    $effect(() =>
        subscribeUiActivity(
            ({ at }) => {
                if (document.hidden) return;
                const target = getTarget();
                if (!target?.file?.can_edit || !target.file.your_turn) return;
                lastActiveAt = at;
                if (lastSentAt !== null && at - lastSentAt < HEARTBEAT_INTERVAL_MS) return;
                lastSentAt = at;
                // Best effort: a lost heartbeat must not interrupt the user's work.
                send(target.params, at).catch((error: unknown) =>
                    console.warn('Could not record active time', error)
                );
            },
            { kinds: ACTIVE_KINDS }
        )
    );

    return {
        get seconds() {
            return isYourTurn(file) ? file.your_active_seconds + liveSeconds : undefined;
        }
    };
}
