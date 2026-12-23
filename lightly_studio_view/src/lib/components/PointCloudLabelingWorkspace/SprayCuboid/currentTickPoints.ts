import type { PointBatch } from '#lib/components/PointCloudViewer/index.ts';
import { mergePointBatches } from '#lib/hooks/useCloudPointFrame/mergePointBatches.ts';
import type { CloudPointFrame } from '#lib/hooks/useCloudPointFrame/types.d.ts';

/** The points captured at the current tick, packed without segments. */
export function getCurrentTickPoints(frame: CloudPointFrame): PointBatch {
    if (!frame.currentTickBatches) return frame.batch;
    return mergePointBatches([...frame.currentTickBatches]);
}
