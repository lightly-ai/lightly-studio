export type PickVerb = 'pick' | 'add' | 'remove';

export interface PointHint {
    canOpen: boolean;
    pickVerb: PickVerb | null;
}

interface GetPointHintParams {
    hoveredSampleId: string | null;
    isHoveredOpenable: boolean;
    pickedSampleIds: readonly string[];
    canPick: boolean;
}

// What a click and a Shift + click on the hovered point do.
export function getPointHint({
    hoveredSampleId,
    isHoveredOpenable,
    pickedSampleIds,
    canPick
}: GetPointHintParams): PointHint | null {
    if (hoveredSampleId === null) return null;
    const pickVerb = canPick ? getPickVerb(hoveredSampleId, pickedSampleIds) : null;
    if (!isHoveredOpenable && pickVerb === null) return null;
    return { canOpen: isHoveredOpenable, pickVerb };
}

// A Shift + click on a region replaces it with one pick, so only existing picks turn the verb
// into add or remove.
function getPickVerb(hoveredSampleId: string, pickedSampleIds: readonly string[]): PickVerb {
    if (pickedSampleIds.length === 0) return 'pick';
    return pickedSampleIds.includes(hoveredSampleId) ? 'remove' : 'add';
}
