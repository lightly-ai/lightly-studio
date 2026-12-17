export { formatDistance, getFlatDistance, isBeyondRange, type EgoRange } from './egoRange';
export {
    clampEgoRangeRadius,
    DEFAULT_EGO_RANGE_SETTINGS,
    MAX_EGO_RANGE_RADIUS,
    MIN_EGO_RANGE_RADIUS,
    resolveEgoFrame,
    sanitizeEgoRangeSettings,
    type EgoRangeSettings
} from './egoRangeSettings';
export { EgoRangeNotice } from './EgoRangeNotice';
export { getUnavailableReason } from './getUnavailableReason';
export { showsEgoRangeNotice } from './showsEgoRangeNotice';
export { useEgoRange } from './useEgoRange.svelte';
