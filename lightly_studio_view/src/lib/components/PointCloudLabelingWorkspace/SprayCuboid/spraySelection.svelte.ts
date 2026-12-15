import type { PointBatch } from '$lib/components/PointCloudViewer';
import {
    fitCuboidToSelection,
    forEachPoint,
    type CuboidBox,
    type SelectionFitView
} from '$lib/components/PointCloudLabelingWorkspace/CuboidDraft';

export type SprayMode = 'add' | 'remove';

export interface SpraySelection {
    readonly points: PointBatch | undefined;
    /** One byte per point of `points`; 1 = selected. */
    readonly mask: Uint8Array;
    readonly count: number;
    /** Increments on every change; renderers key on it. */
    readonly version: number;
    readonly previewBox: CuboidBox | null;
    /** Replaces the points; a different batch clears the selection. */
    setPoints(points: PointBatch | undefined): void;
    apply(
        indices: readonly number[],
        mode: SprayMode,
        view: SelectionFitView,
        groundZ: number | null
    ): void;
    clear(): void;
    /** Packed xyz of the selected points. */
    getSelectedPositions(): Float32Array;
}

export function createSpraySelection(): SpraySelection {
    let points: PointBatch | undefined;
    let mask = new Uint8Array(0);
    let version = $state(0);
    let count = $state(0);
    let strokeView = $state<SelectionFitView | null>(null);
    let groundZ = $state<number | null>(null);
    // The first stroke fixes the ground, and null (no ground found) is a valid result.
    let hasGround = false;

    function getSelectedPositions(): Float32Array {
        const selected = new Float32Array(count * 3);
        let pointIndex = 0;
        let offset = 0;
        forEachPoint(points, (x, y, z) => {
            if (mask[pointIndex++]) {
                selected[offset] = x;
                selected[offset + 1] = y;
                selected[offset + 2] = z;
                offset += 3;
            }
        });
        return selected;
    }

    const previewBox = $derived.by(() => {
        void version;
        if (!strokeView) return null;
        return fitCuboidToSelection(getSelectedPositions(), groundZ, strokeView);
    });

    function resetSelection() {
        mask.fill(0);
        count = 0;
        strokeView = null;
        groundZ = null;
        hasGround = false;
        version++;
    }

    function recordGround(strokeGroundZ: number | null) {
        if (hasGround) return;
        groundZ = strokeGroundZ;
        hasGround = true;
    }

    function countPoints(batch: PointBatch | undefined): number {
        let total = 0;
        forEachPoint(batch, () => total++);
        return total;
    }

    return {
        get points() {
            return points;
        },
        get mask() {
            return mask;
        },
        get count() {
            return count;
        },
        get version() {
            return version;
        },
        get previewBox() {
            return previewBox;
        },
        setPoints(nextPoints) {
            if (nextPoints === points) return;
            points = nextPoints;
            mask = new Uint8Array(countPoints(nextPoints));
            resetSelection();
        },
        apply(indices, mode, view, strokeGroundZ) {
            const value = mode === 'add' ? 1 : 0;
            let changed = 0;
            for (const index of indices) {
                if (!Number.isInteger(index) || index < 0 || index >= mask.length) continue;
                if (mask[index] === value) continue;
                mask[index] = value;
                changed += value ? 1 : -1;
            }
            if (changed === 0) return;
            strokeView = view;
            recordGround(strokeGroundZ);
            count += changed;
            if (count === 0) {
                strokeView = null;
                groundZ = null;
                hasGround = false;
            }
            version++;
        },
        clear: resetSelection,
        getSelectedPositions
    };
}
