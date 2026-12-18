import { get, writable, type Readable } from 'svelte/store';
import { toast } from 'svelte-sonner';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import {
    HISTORY_REQUEST,
    useGlobalStorage,
    usePostHog,
    useUpdateAnnotationsMutation,
    type EditRequestOptions
} from '#lib/hooks/index.ts';
import { addPolygonUpdateToUndoStack } from '#lib/services/addPolygonUpdateToUndoStack.ts';
import { annotationIds } from '#lib/services/annotationIdMap.ts';
import {
    createEditedPolygon,
    type EditedPolygon,
    type EditedPolygons
} from '#lib/services/editedPolygon.ts';
import type { PolygonParts } from '#lib/utils/index.ts';

const SAVE_ERROR_MESSAGE = 'Failed to save the polygon. Please try again.';

export type PolygonEditKind =
    | 'move_vertex'
    | 'insert_vertex'
    | 'delete_vertex'
    | 'move_part'
    | 'delete_part'
    | 'move_polygon'
    | 'add_part';

interface SavePolygonInput {
    annotationId: string;
    previous: PolygonParts;
    next: PolygonParts;
    edit: PolygonEditKind;
}

/** Resolves to whether it saved. */
export type SavePolygon = (input: SavePolygonInput) => Promise<boolean>;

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
    // The entry that a failed write puts back, by the entry of each write in progress.
    const fallbacks = new Map<EditedPolygon, EditedPolygon | undefined>();

    const recordParts = (annotationId: string, parts: PolygonParts) => {
        const base = getAnnotations().find((annotation) => annotation.sample_id === annotationId);
        if (!base) return undefined;
        const entry = createEditedPolygon(base, parts);
        editedPolygons.update((entries) => ({ ...entries, [annotationId]: entry }));
        return entry;
    };

    // A newer write may have replaced `written` meanwhile. Its entry then stays, and it falls back
    // to the entry of `written`, so a later failure cannot show parts that the server rejected.
    const restoreEntry = (annotationId: string, written: EditedPolygon) => {
        const fallback = fallbacks.get(written);
        fallbacks.delete(written);
        for (const [pending, pendingFallback] of fallbacks) {
            if (pendingFallback === written) fallbacks.set(pending, fallback);
        }
        editedPolygons.update((entries) => {
            if (entries[annotationId] !== written) return entries;
            const restored = { ...entries };
            if (fallback) restored[annotationId] = fallback;
            else delete restored[annotationId];
            return restored;
        });
    };

    // After a write for an annotation that is not shown, the cache can still hold the base of the
    // replaced entry, which would show its parts again. A newer entry stays.
    const dropEntry = (annotationId: string, replaced: EditedPolygon) => {
        editedPolygons.update((entries) => {
            if (entries[annotationId] !== replaced) return entries;
            const kept = { ...entries };
            delete kept[annotationId];
            return kept;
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
        if (written) fallbacks.set(written, replaced);
        const collectionId = getCollectionId();
        try {
            await updateAnnotations(
                [{ annotation_id: id, collection_id: collectionId, polygons: parts }],
                collectionId,
                options
            );
        } catch (error) {
            if (written) restoreEntry(id, written);
            throw error;
        }
        if (written) fallbacks.delete(written);
        else if (replaced) dropEntry(id, replaced);
        refetch();
    };

    const save: SavePolygon = async ({ annotationId, previous, next, edit }) => {
        const collectionId = getCollectionId();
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
        trackEvent('polygon_edited', { collection_id: collectionId, edit });
        return true;
    };

    return { editedPolygons: { subscribe: editedPolygons.subscribe }, save };
}
