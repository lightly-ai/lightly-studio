import { getColorByLabel } from '#lib/utils/getColorByLabel.ts';

/**
 * A labeled range on a timeline. Video timelines give `start` and `end` in seconds, MCAP
 * timelines give them as inclusive tick positions.
 */
export interface TimelineAction {
    id: string;
    label: string;
    start: number;
    end: number;
    /** Fill color derived from the label. */
    color: string;
    /** Color for text and borders on top of {@link color}. */
    contrastColor: string;
}

type LaneAssigned<T> = T & { lane: number };

const ACTION_FILL_ALPHA = 0.7;

/** The fill and contrast colors of an action with the given label. */
export function getActionColors(label: string): Pick<TimelineAction, 'color' | 'contrastColor'> {
    const { color, contrastColor } = getColorByLabel(label, ACTION_FILL_ALPHA);
    return { color, contrastColor };
}

/**
 * Puts each action on the first lane that is free at its start, so overlapping actions stack
 * into separate rows instead of hiding one another.
 */
function placeOnLanes<T extends TimelineAction>(
    actions: T[],
    isLaneFree: (laneEnd: number, start: number) => boolean
): { actions: LaneAssigned<T>[]; laneCount: number } {
    const sorted = [...actions].sort((a, b) => a.start - b.start);
    const laneEnds: number[] = [];
    const placed = sorted.map((action) => {
        const freeLane = laneEnds.findIndex((laneEnd) => isLaneFree(laneEnd, action.start));
        const lane = freeLane === -1 ? laneEnds.length : freeLane;
        laneEnds[lane] = action.end;
        return { ...action, lane };
    });
    return { actions: placed, laneCount: laneEnds.length };
}

/** Assigns lanes to actions whose ends are inclusive ticks: touching actions share a tick. */
export function assignActionLanes<T extends TimelineAction>(actions: T[]) {
    return placeOnLanes(actions, (laneEnd, start) => laneEnd < start);
}

/** Assigns lanes to actions on a continuous time axis: an action can start where one ends. */
export function assignContinuousActionLanes<T extends TimelineAction>(actions: T[]) {
    return placeOnLanes(actions, (laneEnd, start) => laneEnd <= start);
}
