import type { TickData } from '#lib/hooks/useTickData/fetchTickData.ts';
import { mergeAccumulatedFrames } from './mergeAccumulatedFrames';
import type { CloudPointFrame } from './types';

/** Keeps the displayed batch stable when a query reselects the same sensor snapshots. */
export function createAccumulatedFrameSelector() {
    let previousTicks: TickData[] = [];
    let previousChannels: string | undefined;
    let previousCurrentTickIndex: number | undefined;
    let previousFrame: CloudPointFrame | undefined;
    return (
        ticks: TickData[],
        selectedChannelIds?: number[],
        currentTickIndex?: number
    ): CloudPointFrame => {
        const channels = JSON.stringify(selectedChannelIds);
        if (
            previousFrame &&
            channels === previousChannels &&
            currentTickIndex === previousCurrentTickIndex &&
            ticks.length === previousTicks.length &&
            ticks.every((tick, index) => tick === previousTicks[index])
        )
            return previousFrame;
        const frame = mergeAccumulatedFrames(ticks, selectedChannelIds, currentTickIndex);
        previousTicks = ticks;
        previousChannels = channels;
        previousCurrentTickIndex = currentTickIndex;
        previousFrame = frame;
        return frame;
    };
}
