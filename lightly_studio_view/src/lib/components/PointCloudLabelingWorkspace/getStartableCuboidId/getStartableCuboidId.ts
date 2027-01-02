import type { TickDetailView } from '#lib/api/lightly_studio_local/index.ts';
import type { LockableTickAnnotation } from '../useCuboidLocks';

interface GetStartableCuboidIdParams {
    /** Annotations of the loaded tick. */
    annotations: readonly TickDetailView['annotations'][number][];
    selectedCuboidId: string | null;
    isEditingMode: boolean;
    isLocked: (annotation: LockableTickAnnotation) => boolean;
}

/** Returns the selected cuboid if it can start a track: untracked, unlocked, and in edit mode. */
export function getStartableCuboidId({
    annotations,
    selectedCuboidId,
    isEditingMode,
    isLocked
}: GetStartableCuboidIdParams): string | null {
    if (!isEditingMode) return null;
    const selected = annotations.find(({ sample_id }) => sample_id === selectedCuboidId);
    if (!selected?.cuboid_3d_details || selected.object_track_id) return null;
    return isLocked(selected) ? null : selected.sample_id;
}
