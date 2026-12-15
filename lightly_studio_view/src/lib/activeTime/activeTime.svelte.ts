import { subscribeUiActivity, type UiActivityKind } from '$lib/utils';
import type { WorkflowFile, WorkflowFileParams } from '$lib/hooks';
import { sendHeartbeat } from './sendHeartbeat';

// The workflow service counts gaps up to 60 s between heartbeats as active.
export const HEARTBEAT_INTERVAL_MS = 15_000;
const ACTIVE_KINDS: UiActivityKind[] = [
    'click',
    'key',
    'wheel',
    'drag',
    'pointer-move',
    'edit',
    'playback'
];

export interface ActiveTimeTarget {
    params: WorkflowFileParams;
    file: WorkflowFile | undefined;
}

type SendHeartbeat = (params: WorkflowFileParams, at: number) => Promise<void>;

export function trackActiveTime(
    getTarget: () => ActiveTimeTarget | null,
    send: SendHeartbeat = sendHeartbeat
): void {
    let lastSentAt: number | null = null;
    $effect(() =>
        subscribeUiActivity(
            ({ at }) => {
                const target = getTarget();
                if (!target?.file?.can_edit || !target.file.your_turn) return;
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
}
