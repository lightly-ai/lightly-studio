import type { TimeSeriesSignal } from './types';

/** Returns the x of the data that is nearest to `x`, or `x` when there is no data. */
export function findNearestX(signals: readonly TimeSeriesSignal[], x: number): number {
    let nearest = x;
    let nearestDistance = Infinity;
    for (const signal of signals) {
        for (const point of signal.points) {
            const distance = Math.abs(point.x - x);
            if (distance >= nearestDistance) continue;
            nearest = point.x;
            nearestDistance = distance;
        }
    }
    return nearest;
}
