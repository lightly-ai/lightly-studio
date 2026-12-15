import { workflowFilePath, type WorkflowFileParams } from '$lib/hooks';

export async function sendHeartbeat(
    params: WorkflowFileParams,
    at: number,
    startsSpan: boolean
): Promise<void> {
    const response = await fetch(`${workflowFilePath(params)}/heartbeats`, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ at: new Date(at).toISOString(), starts_span: startsSpan })
    });
    if (!response.ok) throw new Error(`Could not record active time (${response.status})`);
}
