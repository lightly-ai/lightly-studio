import { get, writable, type Readable } from 'svelte/store';
import { toast } from 'svelte-sonner';
import type { AnnotationView } from '$lib/api/lightly_studio_local';
import { useGlobalStorage } from '$lib/hooks/useGlobalStorage';
import { usePostHog } from '$lib/hooks/usePostHog';
import { HISTORY_REQUEST, type EditRequestOptions } from '$lib/hooks/useReversibleActions';
import { useUpdateAnnotationsMutation } from '$lib/hooks/useUpdateAnnotationsMutation/useUpdateAnnotationsMutation';
import { addPolygonUpdateToUndoStack } from '$lib/services/addPolygonUpdateToUndoStack';
import { annotationIds } from '$lib/services/annotationIdMap';
import {
    createEditedPolygon,
    type EditedPolygon,
    type EditedPolygons
} from '$lib/services/editedPolygon';
import type { PolygonParts } from '$lib/utils';

const SAVE_ERROR_MESSAGE = 'Failed to save the polygon. Please try again.';

export type PolygonEditKind =
    | 'move_vertex'
    | 'insert_vertex'
    | 'delete_vertex'
    | 'move_part'
    | 'delete_part'
    | 'move_polygon'
    | 'add_part';

/** Resolves to whether it saved. */
export type SavePolygon = (input: {
    annotationId: string;
    previous: PolygonParts;
    next: PolygonParts;
    edit: PolygonEditKind;
}) => Promise<boolean>;

interface UsePolygonSaveParams {
    getCollectionId: () => string;
    /** The server's annotations of the shown sample (the container's `annotations`). */
    getAnnotations: () => AnnotationView[];
    refetch: () => void;
}

interface UsePolygonSaveReturn {
    editedPolygons: Readable<EditedPolygons>;
    save: SavePolygon;
}

/** Saves polygon edits and adds their undo entries. Call it during component init. */
export function usePolygonSave({
    getCollectionId,
    getAnnotations,
    refetch
}: UsePolygonSaveParams): UsePolygonSaveReturn {
    const { updateAnnotations } = useUpdateAnnotationsMutation({ getCollectionId });
    const { addReversibleAction } = useGlobalStorage();
    const { trackEvent } = usePostHog();
    const editedPolygons = writable<EditedPolygons>({});

    const recordParts = (annotationId: string, parts: PolygonParts) => {
        const base = getAnnotations().find((annotation) => annotation.sample_id === annotationId);
        if (!base) return undefined;
        const entry = createEditedPolygon(base, parts);
        editedPolygons.update((entries) => ({ ...entries, [annotationId]: entry }));
        return entry;
    };

    // A newer write may have replaced `written` meanwhile. Its entry then stays.
    const restoreEntry = (
        annotationId: string,
        written: EditedPolygon,
        replaced: EditedPolygon | undefined
    ) => {
        editedPolygons.update((entries) => {
            if (entries[annotationId] !== written) return entries;
            const restored = { ...entries };
            if (replaced) restored[annotationId] = replaced;
            else delete restored[annotationId];
            return restored;
        });
    };

    const write = async (
        annotationId: string,
        parts: PolygonParts,
        options: EditRequestOptions = {}
    ) => {
        const id = annotationIds.resolve(annotationId);
        // The replaced entry holds the last parts that reached the server. The cache may not
        // have them yet.
        const replaced = get(editedPolygons)[id];
        const written = recordParts(id, parts);
        const collectionId = getCollectionId();
        try {
            await updateAnnotations(
                [{ annotation_id: id, collection_id: collectionId, polygons: parts }],
                collectionId,
                options
            );
        } catch (error) {
            if (written) restoreEntry(id, written, replaced);
            throw error;
        }
        refetch();
    };

    const save: SavePolygon = async ({ annotationId, previous, next, edit }) => {
        try {
            await write(annotationId, next);
        } catch (error) {
            console.error('Failed to save the polygon:', error);
            toast.error(SAVE_ERROR_MESSAGE);
            return false;
        }
        addPolygonUpdateToUndoStack({
            annotationId,
            previous,
            next,
            description: edit === 'add_part' ? 'Add polygon part' : 'Edit polygon',
            addReversibleAction,
            write: (historyAnnotationId, parts) =>
                write(historyAnnotationId, parts, HISTORY_REQUEST)
        });
        trackEvent('polygon_edited', { collection_id: getCollectionId(), edit });
        return true;
    };

    return { editedPolygons: { subscribe: editedPolygons.subscribe }, save };
}
