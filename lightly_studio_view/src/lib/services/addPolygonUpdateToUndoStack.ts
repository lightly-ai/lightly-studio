import type { ReversibleAction } from '$lib/hooks/useReversibleActions';
import type { PolygonParts } from '$lib/utils';

export const POLYGON_EDIT_GROUP_ID = 'polygon-edit';

export const addPolygonUpdateToUndoStack = ({
    annotationId,
    previous,
    next,
    description,
    addReversibleAction,
    write
}: {
    annotationId: string;
    previous: PolygonParts;
    next: PolygonParts;
    description: 'Edit polygon' | 'Add polygon part';
    addReversibleAction: (action: ReversibleAction) => void;
    /** The save hook's history write. It resolves the ID, records the parts and refetches. */
    write: (annotationId: string, parts: PolygonParts) => Promise<void>;
}) => {
    addReversibleAction({
        id: `polygon-edit-${annotationId}-${Date.now()}`,
        description,
        execute: () => write(annotationId, previous),
        redo: () => write(annotationId, next),
        timestamp: new Date(),
        groupId: POLYGON_EDIT_GROUP_ID
    });
};
