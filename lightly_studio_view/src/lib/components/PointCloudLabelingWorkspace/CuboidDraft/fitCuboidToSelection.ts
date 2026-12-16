import { MIN_CUBOID_EXTENT, type AxisExtent, type CuboidBox } from './cuboidDraft';
import { GROUND_CONTACT_DISTANCE } from './fitCuboidToPoints';

/** Fewest selected points that give a cuboid. */
export const MIN_SPRAY_POINTS = 5;
/** Fewest points that give a heading from their shape. */
const MIN_HEADING_POINTS = 10;
/**
 * Ratio of the best to the mean heading score that makes the heading clear. Measured ratios:
 * round blobs score up to approximately 1.3, boxes and L-shapes approximately 6.9.
 */
const MIN_HEADING_SCORE_RATIO = 1.5;
/** Smallest point distance to a rectangle side in the heading score, in metres. */
const MIN_SIDE_DISTANCE = 0.01;
/** Fewest points that the outlier trim applies to. */
const MIN_TRIM_POINTS = 10;
/** Percentile of the distances from the median that sets the outlier threshold. */
const TRIM_PERCENTILE = 0.8;
/** Factor on the percentile distance that gives the outlier threshold. */
const TRIM_DISTANCE_FACTOR = 2;
/** Smallest outlier threshold, in metres. */
const MIN_TRIM_DISTANCE = 0.3;
/** Heading candidates: one for each degree of a quarter turn. */
const HEADING_CANDIDATES = Array.from({ length: 90 }, (_, degree) => (degree * Math.PI) / 180);

export interface SelectionFitView {
    /** Heading for footprints without a clear heading, in radians. */
    yaw: number;
    /** Viewer position on the ground plane; the heading points away from it. */
    origin: readonly [number, number];
}

interface SelectedPoints {
    xs: number[];
    ys: number[];
    zs: number[];
}

interface Footprint {
    center: [number, number];
    /** Extent along the heading. */
    length: number;
    width: number;
    yaw: number;
}

/** Cuboid around the points (packed xyz); null below MIN_SPRAY_POINTS. groundZ null: the bottom is the lowest point. */
export function fitCuboidToSelection(
    points: Float32Array,
    groundZ: number | null,
    view: SelectionFitView
): CuboidBox | null {
    if (points.length / 3 < MIN_SPRAY_POINTS) return null;
    const selected = removeStrayPoints(unpackPoints(points));
    const footprint = fitFootprint(selected, view);
    const height = getSelectionHeight(selected.zs, groundZ);
    return toCuboidBox(footprint, height);
}

/** Full height of the sprayed points, with the bottom on the ground when they rest on it. */
function getSelectionHeight(zs: number[], groundZ: number | null): AxisExtent {
    const range = getRange(zs);
    const standsOnGround =
        groundZ !== null && groundZ <= range.min && range.min - groundZ <= GROUND_CONTACT_DISTANCE;
    return { min: standsOnGround ? groundZ : range.min, max: range.max };
}

function unpackPoints(points: Float32Array): SelectedPoints {
    const selected: SelectedPoints = { xs: [], ys: [], zs: [] };
    for (let offset = 0; offset + 2 < points.length; offset += 3) {
        selected.xs.push(points[offset]);
        selected.ys.push(points[offset + 1]);
        selected.zs.push(points[offset + 2]);
    }
    return selected;
}

/** Points without those far from the median in the top view. */
function removeStrayPoints(selected: SelectedPoints): SelectedPoints {
    const count = selected.xs.length;
    if (count < MIN_TRIM_POINTS) return selected;
    const medianX = getMedian(selected.xs);
    const medianY = getMedian(selected.ys);
    const distances = selected.xs.map((x, index) =>
        Math.hypot(x - medianX, selected.ys[index] - medianY)
    );
    const threshold = Math.max(
        TRIM_DISTANCE_FACTOR * getPercentile(distances, TRIM_PERCENTILE),
        MIN_TRIM_DISTANCE
    );
    const isKept = (_: number, index: number) => distances[index] <= threshold;
    return {
        xs: selected.xs.filter(isKept),
        ys: selected.ys.filter(isKept),
        zs: selected.zs.filter(isKept)
    };
}

function getMedian(values: number[]): number {
    return getPercentile(values, 0.5);
}

/** Nearest-rank percentile; fraction in [0, 1]. */
function getPercentile(values: number[], fraction: number): number {
    const sorted = [...values].sort((a, b) => a - b);
    const rank = Math.max(Math.ceil(fraction * sorted.length) - 1, 0);
    return sorted[rank];
}

/** Footprint along the shape's heading, or along the view heading without a clear one. */
function fitFootprint(selected: SelectedPoints, view: SelectionFitView): Footprint {
    const heading = findHeading(selected.xs, selected.ys);
    if (heading === null) return measureFootprint(selected, view.yaw);
    const footprint = useLongerSideAsLength(measureFootprint(selected, heading));
    return faceAwayFromViewer(footprint, view.origin);
}

/**
 * Angle in [0°, 90°) of the rectangle that the points hug best, by the closeness criterion of
 * Zhang et al. 2017, "Efficient L-Shape Fitting for Vehicle Detection Using Laser Scanners".
 * Null with too few points or for a nearly round footprint.
 */
function findHeading(xs: number[], ys: number[]): number | null {
    if (xs.length < MIN_HEADING_POINTS) return null;
    const scores = HEADING_CANDIDATES.map((angle) => getClosenessScore(xs, ys, angle));
    const bestScore = Math.max(...scores);
    const meanScore = scores.reduce((sum, score) => sum + score, 0) / scores.length;
    if (bestScore < MIN_HEADING_SCORE_RATIO * meanScore) return null;
    return HEADING_CANDIDATES[scores.indexOf(bestScore)];
}

/** Sum of the inverse distances of the points to the nearest side of the rectangle at the angle. */
function getClosenessScore(xs: number[], ys: number[], angle: number): number {
    const along = projectOnAxis(xs, ys, angle);
    const across = projectOnAxis(xs, ys, angle + Math.PI / 2);
    const alongRange = getRange(along);
    const acrossRange = getRange(across);
    let score = 0;
    for (let index = 0; index < along.length; index++) {
        const sideDistance = Math.min(
            getDistanceToSide(along[index], alongRange),
            getDistanceToSide(across[index], acrossRange)
        );
        score += 1 / Math.max(sideDistance, MIN_SIDE_DISTANCE);
    }
    return score;
}

function projectOnAxis(xs: number[], ys: number[], angle: number): number[] {
    const cos = Math.cos(angle);
    const sin = Math.sin(angle);
    return xs.map((x, index) => x * cos + ys[index] * sin);
}

function getRange(values: number[]): AxisExtent {
    let min = Infinity;
    let max = -Infinity;
    for (const value of values) {
        min = Math.min(min, value);
        max = Math.max(max, value);
    }
    return { min, max };
}

function getDistanceToSide(value: number, range: AxisExtent): number {
    return Math.min(value - range.min, range.max - value);
}

/** Rectangle around the points with its length along the yaw. */
function measureFootprint(selected: SelectedPoints, yaw: number): Footprint {
    const along = getRange(projectOnAxis(selected.xs, selected.ys, yaw));
    const across = getRange(projectOnAxis(selected.xs, selected.ys, yaw + Math.PI / 2));
    const middleAlong = (along.min + along.max) / 2;
    const middleAcross = (across.min + across.max) / 2;
    const cos = Math.cos(yaw);
    const sin = Math.sin(yaw);
    return {
        center: [middleAlong * cos - middleAcross * sin, middleAlong * sin + middleAcross * cos],
        length: along.max - along.min,
        width: across.max - across.min,
        yaw
    };
}

function useLongerSideAsLength(footprint: Footprint): Footprint {
    if (footprint.length >= footprint.width) return footprint;
    const { length, width, yaw } = footprint;
    return { ...footprint, length: width, width: length, yaw: yaw + Math.PI / 2 };
}

/** The front and the back of a footprint look the same: the heading points away from the viewer. */
function faceAwayFromViewer(footprint: Footprint, origin: readonly [number, number]): Footprint {
    const { center, yaw } = footprint;
    const facing =
        Math.cos(yaw) * (center[0] - origin[0]) + Math.sin(yaw) * (center[1] - origin[1]);
    return facing < 0 ? { ...footprint, yaw: yaw + Math.PI } : footprint;
}

function toCuboidBox(footprint: Footprint, height: AxisExtent): CuboidBox {
    const { center, length, width, yaw } = footprint;
    const atLeastMinimum = (extent: number) => Math.max(extent, MIN_CUBOID_EXTENT);
    // The minimum height grows the box upwards, so that it does not reach below the ground.
    const boxHeight = atLeastMinimum(height.max - height.min);
    return {
        center: [center[0], center[1], height.min + boxHeight / 2],
        size: [atLeastMinimum(length), atLeastMinimum(width), boxHeight],
        yaw: normalizeYaw(yaw)
    };
}

/** Yaw in (−π, π]. */
function normalizeYaw(yaw: number): number {
    const fullTurn = 2 * Math.PI;
    const wrapped = yaw - fullTurn * Math.floor(yaw / fullTurn);
    return wrapped > Math.PI ? wrapped - fullTurn : wrapped;
}
