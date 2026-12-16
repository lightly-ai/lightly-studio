import type { PointBatch } from '$lib/components/PointCloudViewer';
import { mergePointBatches } from '$lib/hooks/useCloudPointFrame/mergePointBatches';
import type { CloudPointFrame } from '$lib/hooks/useCloudPointFrame/types';

/** The points captured at the current tick, packed without segments. */
export function getCurrentTickPoints(frame: CloudPointFrame): PointBatch {
    if (!frame.currentTickBatches) return frame.batch;
    return mergePointBatches([...frame.currentTickBatches]);
}
