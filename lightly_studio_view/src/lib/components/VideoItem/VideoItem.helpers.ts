// The backend makes preview clips of at most this size (`PREVIEW_MAX_SIDE_PX` in `preview.py`).
const PREVIEW_MAX_SIDE_PX = 480;
// The grid posters use the same cap.
const MAX_DEVICE_PIXEL_RATIO = 2;

interface IsLargeTileParams {
    size: number;
    devicePixelRatio: number;
}

/** Returns whether a tile is larger than the preview clip, so the clip would look blurry. */
export function isLargeTile({ size, devicePixelRatio }: IsLargeTileParams): boolean {
    return size * Math.min(devicePixelRatio, MAX_DEVICE_PIXEL_RATIO) > PREVIEW_MAX_SIDE_PX;
}
