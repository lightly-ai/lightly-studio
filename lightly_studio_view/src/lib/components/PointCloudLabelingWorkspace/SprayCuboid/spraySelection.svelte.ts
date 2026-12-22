import type { PointBatch } from '#lib/components/PointCloudViewer/index.ts';
import {
    fitCuboidToSelection,
    estimateGroundHeight,
    forEachPoint,
    type CuboidBox,
    type SelectionFitView
} from '#lib/components/PointCloudLabelingWorkspace/CuboidDraft/index.ts';

/** Ground search distance in metres beyond the footprint of the box. */
const GROUND_SEARCH_MARGIN = 1;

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
    /** Packed xyz of the selected points. All callers share one array per version; do not change it. */
    getSelectedPositions(): Float32Array;
}

export function createSpraySelection(): SpraySelection {
    let points: PointBatch | undefined;
    let mask = new Uint8Array(0);
    let version = $state(0);
    let count = $state(0);
    let strokeView = $state<SelectionFitView | null>(null);
    let groundZ = $state<number | null>(null);

    // The preview and each viewport read the positions, so collect them once per version.
    const selectedPositions = $derived.by(() => {
        void version;
        return collectSelectedPositions();
    });

    function collectSelectedPositions(): Float32Array {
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
        if (!strokeView) return null;
        const box = fitCuboidToSelection(selectedPositions, groundZ, strokeView);
        if (!box) return null;
        // The stroke ground reaches far and can be lower than the ground under the box.
        const groundUnderBox = estimateGroundHeight(
            points,
            box.center[0],
            box.center[1],
            Math.hypot(box.size[0], box.size[1]) / 2 + GROUND_SEARCH_MARGIN
        );
        if (groundUnderBox === null) return box;
        return fitCuboidToSelection(selectedPositions, groundUnderBox, strokeView);
    });

    function resetSelection() {
        mask.fill(0);
        count = 0;
        strokeView = null;
        groundZ = null;
        version++;
    }

    /** Keeps the lowest ground: a stroke can start on a curb and a later one can reach the road. */
    function recordGround(strokeGroundZ: number | null) {
        if (strokeGroundZ === null) return;
        groundZ = groundZ === null ? strokeGroundZ : Math.min(groundZ, strokeGroundZ);
    }

    /** Writes the value at the valid indices and returns how many of them changed. */
    function setMask(indices: readonly number[], value: 0 | 1): number {
        let changed = 0;
        for (const index of indices) {
            if (!Number.isInteger(index) || index < 0 || index >= mask.length) continue;
            if (mask[index] === value) continue;
            mask[index] = value;
            changed++;
        }
        return changed;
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
            const changed = setMask(indices, mode === 'add' ? 1 : 0);
            if (changed === 0) return;
            strokeView = view;
            if (mode === 'add') recordGround(strokeGroundZ);
            count += mode === 'add' ? changed : -changed;
            if (count === 0) {
                strokeView = null;
                groundZ = null;
            }
            version++;
        },
        clear: resetSelection,
        getSelectedPositions: () => selectedPositions
    };
}
