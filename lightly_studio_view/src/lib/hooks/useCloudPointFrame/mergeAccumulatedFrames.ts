import type { TickData } from '#lib/hooks/useTickData/fetchTickData.ts';
import { mergeCloudPointFrames } from './mergeCloudPointFrames';
import type { CloudPointFrame } from './types';

type TickPointCloud = TickData['pointClouds'][number];

const captureKey = (frame: TickPointCloud) =>
    JSON.stringify([frame.channelId, frame.timestampNs, frame.frameId]);

/**
 * Merges each selected sensor capture once, even when neighboring ticks share it. When several
 * ticks accumulate, `currentTickBatches` lists the kept captures that belong to the tick at
 * `currentTickIndex`.
 */
export function mergeAccumulatedFrames(
    ticks: TickData[],
    selectedChannelIds?: number[],
    currentTickIndex = 0
): CloudPointFrame {
    const seen = new Set<string>();
    const kept = ticks
        .flatMap((tick) => tick.pointClouds)
        .filter((frame) => {
            if (selectedChannelIds && !selectedChannelIds.includes(frame.channelId)) return false;
            const key = captureKey(frame);
            if (seen.has(key)) return false;
            seen.add(key);
            return true;
        });
    const [first, ...rest] = kept;
    if (!first) throw new Error('No point cloud channels to load.');
    const merged = rest.length
        ? mergeCloudPointFrames([first, ...rest], { segmented: true })
        : first;
    if (ticks.length < 2) return merged;

    const currentKeys = new Set((ticks[currentTickIndex]?.pointClouds ?? []).map(captureKey));
    return {
        ...merged,
        currentTickBatches: kept
            .filter((frame) => currentKeys.has(captureKey(frame)))
            .map((frame) => frame.batch)
    };
}
