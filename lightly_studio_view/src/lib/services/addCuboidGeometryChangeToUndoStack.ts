import type { Cuboid3dCreate } from '#lib/api/lightly_studio_local/index.ts';
import {
    HISTORY_REQUEST,
    type EditRequestOptions,
    type ReversibleAction
} from '#lib/hooks/useReversibleActions.ts';
import { annotationIds } from '#lib/services/annotationIdMap.ts';

export const CUBOID_GEOMETRY_CHANGE_GROUP_ID = 'cuboid-geometry-change';

export const addCuboidGeometryChangeToUndoStack = ({
    annotationId,
    previousCuboid,
    nextCuboid,
    addReversibleAction,
    restoreGeometry
}: {
    annotationId: string;
    /** The geometry and interpolation flag before the change. */
    previousCuboid: Cuboid3dCreate;
    /** The geometry and interpolation flag after the change. */
    nextCuboid: Cuboid3dCreate;
    addReversibleAction: (action: ReversibleAction) => void;
    restoreGeometry: (
        annotationId: string,
        cuboid: Cuboid3dCreate,
        options: EditRequestOptions
    ) => Promise<boolean>;
}) => {
    const applyGeometry = async (cuboid: Cuboid3dCreate) => {
        const currentId = annotationIds.resolve(annotationId);
        const applied = await restoreGeometry(currentId, cuboid, HISTORY_REQUEST);
        // A rejected action stays in its history, so the user can try again.
        if (!applied) {
            throw new Error(`Failed to restore the geometry of annotation ${currentId}.`);
        }
    };

    addReversibleAction({
        id: `cuboid-geometry-change-${annotationId}-${Date.now()}`,
        description: 'Edit cuboid',
        execute: () => applyGeometry(previousCuboid),
        redo: () => applyGeometry(nextCuboid),
        timestamp: new Date(),
        groupId: CUBOID_GEOMETRY_CHANGE_GROUP_ID
    });
};
