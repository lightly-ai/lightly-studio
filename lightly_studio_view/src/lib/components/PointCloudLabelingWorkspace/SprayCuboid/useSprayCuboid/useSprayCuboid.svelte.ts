import { untrack } from 'svelte';
import { fromStore } from 'svelte/store';
import type { PointBatch } from '#lib/components/PointCloudViewer/index.ts';
import type { CuboidBox } from '#lib/components/PointCloudLabelingWorkspace/CuboidDraft/index.ts';
import { useLocalStorage } from '#lib/hooks/useLocalStorage/useLocalStorage.ts';
import { clampBrushRadius, SPRAY_BRUSH_RADIUS, stepBrushRadius } from '../sprayBrushRadius';
import { createSpraySelection, type SpraySelection } from '../spraySelection.svelte';

const BRUSH_RADIUS_STORAGE_KEY = 'lightlyStudio_pointCloudSprayBrushRadius';

export interface SprayCuboid {
    readonly selection: SpraySelection;
    readonly brushRadius: number;
    /** True while R is held; brush samples remove instead of add. */
    readonly isErasing: boolean;
    setErasing(isErasing: boolean): void;
    stepBrushRadius(direction: 1 | -1): void;
    /** Saves the preview box; no-op without one or while a save runs. Clears that selection after success. */
    save(): Promise<void>;
    clear(): void;
}

interface UseSprayCuboidParams {
    /** Points of the current tick; a different batch clears the selection. */
    getPoints: () => PointBatch | undefined;
    getIsActive: () => boolean;
    /**
     * Creates the cuboid and calls `onCreated` only after a successful creation.
     * `onCreated` reports whether the saved selection was still current, and clears it when it was.
     */
    createCuboid: (box: CuboidBox, onCreated: () => Promise<boolean>) => Promise<void>;
}

/** Spray state shared by all viewports of the workspace. */
export function useSprayCuboid({
    getPoints,
    getIsActive,
    createCuboid
}: UseSprayCuboidParams): SprayCuboid {
    const selection = createSpraySelection();
    const brushRadius = fromStore(
        useLocalStorage<number>(BRUSH_RADIUS_STORAGE_KEY, SPRAY_BRUSH_RADIUS.initial)
    );
    let isErasing = $state(false);
    let isSaving = false;

    $effect(() => {
        if (!getIsActive()) return;
        const points = getPoints();
        // The selection reads its own state while it resets.
        untrack(() => selection.setPoints(points));
    });

    $effect(() => {
        if (getIsActive()) return;
        untrack(() => selection.clear());
        isErasing = false;
    });

    async function save(): Promise<void> {
        const box = selection.previewBox;
        if (!box || isSaving) return;
        const savedVersion = selection.version;
        isSaving = true;
        try {
            await createCuboid(box, async () => {
                const isSavedSelection = selection.version === savedVersion;
                if (isSavedSelection) selection.clear();
                return isSavedSelection;
            });
        } finally {
            isSaving = false;
        }
    }

    return {
        selection,
        get brushRadius() {
            // The browser storage can hold any value.
            return clampBrushRadius(brushRadius.current);
        },
        get isErasing() {
            return isErasing;
        },
        setErasing(nextIsErasing) {
            isErasing = nextIsErasing;
        },
        stepBrushRadius(direction) {
            brushRadius.current = stepBrushRadius(brushRadius.current, direction);
        },
        save,
        clear: () => selection.clear()
    };
}
