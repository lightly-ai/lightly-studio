import type { AnnotationView } from '$lib/api/lightly_studio_local';
import { useDeleteAnnotationWithUndo } from '$lib/hooks';
import { useAnnotation } from '$lib/hooks/useAnnotation/useAnnotation';
import { useGlobalStorage } from '$lib/hooks/useGlobalStorage';
import type { Polygons } from './polygonGeometry';

interface UsePolygonEditsParams {
    getAnnotation: () => AnnotationView | undefined;
    getCollectionId: () => string;
    refetch: () => void;
}

/** Saves polygon edits, each as one undo step. An empty polygon deletes the annotation. */
export const usePolygonEdits = ({
    getAnnotation,
    getCollectionId,
    refetch
}: UsePolygonEditsParams) => {
    const { addReversibleAction } = useGlobalStorage();
    const { updateAnnotation } = useAnnotation(() => ({
        collectionId: getCollectionId(),
        annotationId: getAnnotation()?.sample_id ?? '',
        enabled: false
    }));
    const { deleteWithUndo } = useDeleteAnnotationWithUndo(getCollectionId);

    const writePolygons = (annotationId: string, polygons: Polygons) =>
        updateAnnotation({
            annotation_id: annotationId,
            collection_id: getCollectionId(),
            polygons
        });

    const savePolygons = async (polygons: Polygons) => {
        const annotation = getAnnotation();
        if (!annotation) return;
        if (polygons.length === 0) {
            await deleteWithUndo(annotation, refetch);
            return;
        }
        const previous = annotation.polygon_details!.polygons;
        await writePolygons(annotation.sample_id, polygons);
        refetch();
        addReversibleAction({
            id: `polygon-change-${annotation.sample_id}-${Date.now()}`,
            description: `Revert polygon change for annotation ${annotation.sample_id}`,
            execute: async () => {
                await writePolygons(annotation.sample_id, previous);
                refetch();
            },
            timestamp: new Date(),
            groupId: 'polygon-change'
        });
    };

    return { savePolygons };
};
