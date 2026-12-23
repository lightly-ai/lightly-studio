import { onDestroy } from 'svelte';
import { toast } from 'svelte-sonner';
import { page } from '$app/state';
import {
    AnnotationType,
    type AnnotationCreateInput,
    type AnnotationView
} from '#lib/api/lightly_studio_local/index.ts';
import {
    getCreateLabelErrorMessage,
    isAnnotationSourceBlocked,
    useAnnotationLabelContext,
    useAnnotationLabels,
    useCollectionWithChildren,
    useCreateAnnotation,
    useCreateLabel,
    useDeleteAnnotation,
    useGlobalStorage,
    usePendingBoxClass,
    usePendingOperations,
    usePendingShapes,
    useStickyClassName
} from '#lib/hooks/index.ts';
import { addAnnotationCreateToUndoStack, createLabelIdLookup } from '#lib/services/index.ts';
import { getPartsBox, type PolygonPoint } from '#lib/utils/index.ts';
import type { PendingChange } from '../../pendingChange';

interface UsePolygonCreateParams {
    getSampleId: () => string;
    getCollectionId: () => string;
    getAnnotations: () => AnnotationView[];
    refetch: () => void;
    onPendingChange?: (change: PendingChange) => void;
}

interface UsePolygonCreateReturn {
    /** Closed polygons that stay on screen until the refetch has their annotations. */
    pendingPolygons: ReturnType<typeof usePendingShapes<PolygonPoint[]>>['shapes'];
    createPolygon: (vertices: PolygonPoint[]) => Promise<void>;
}

/** Creates an annotation for each closed polygon. Call it during component init. */
export function usePolygonCreate({
    getSampleId,
    getCollectionId,
    getAnnotations,
    refetch,
    onPendingChange
}: UsePolygonCreateParams): UsePolygonCreateReturn {
    const pendingPolygons = usePendingShapes<PolygonPoint[]>();
    const { context, setAnnotationId, setLastCreatedAnnotationId } = useAnnotationLabelContext();
    const stickyClass = useStickyClassName(getCollectionId);
    const { requestClass, cancel: cancelClassRequest } = usePendingBoxClass();
    const labels = useAnnotationLabels(() => ({ collectionId: getCollectionId() }));
    const { createLabel } = useCreateLabel({ getCollectionId });
    const { createAnnotation } = useCreateAnnotation({ getCollectionId });
    const { deleteAnnotation } = useDeleteAnnotation({ getCollectionId });
    const { addReversibleAction } = useGlobalStorage();
    const pendingOperations = usePendingOperations({
        operationPrefix: 'polygon',
        onPendingChange: (change: PendingChange) => onPendingChange?.(change)
    });
    const getDatasetId = () => page.params.dataset_id!;
    const { refetch: refetchRootCollection } = useCollectionWithChildren({
        getCollectionId: getDatasetId
    });

    // The ID of the class with the name. A new name creates the class.
    const getLabelId = createLabelIdLookup({
        // Wait for the class list, so an existing class does not count as missing.
        getLabels: async () => labels.data ?? (await labels.refetch()).data ?? [],
        createLabel: async (className) => {
            const label = await createLabel({
                dataset_id: getDatasetId(),
                annotation_label_name: className
            });
            return label.annotation_label_id!;
        },
        getDatasetId
    });

    // The class for a new polygon, or null to drop the polygon. Without a sticky class the
    // polygon waits for a class picked at its box.
    const getNewPolygonClass = async (vertices: PolygonPoint[]): Promise<string | null> => {
        if (isAnnotationSourceBlocked(context)) return null;
        return stickyClass.current ?? requestClass(getPartsBox([vertices]));
    };

    const createPolygon = async (vertices: PolygonPoint[]) => {
        // The view may move to another sample while the class is picked or looked up.
        const parentSampleId = getSampleId();
        const pendingToken = pendingPolygons.start(vertices);
        const className = await getNewPolygonClass(vertices);
        if (!className) {
            pendingPolygons.clear(pendingToken);
            return;
        }
        const pendingOperation = pendingOperations.startPending();
        try {
            const input: AnnotationCreateInput = {
                parent_sample_id: parentSampleId,
                annotation_type: AnnotationType.POLYGON,
                annotation_label_id: await getLabelId(className),
                annotation_collection_name: context.annotationSource ?? undefined,
                polygons: [vertices]
            };
            const annotation = await createAnnotation(input);
            onPolygonCreated(annotation, input, pendingToken);
            toast.success('Annotation created successfully');
        } catch (error) {
            pendingPolygons.clear(pendingToken);
            toast.error(
                getCreateLabelErrorMessage(error, 'Failed to create annotation. Please try again.')
            );
            console.error('Error creating annotation:', error);
        } finally {
            pendingOperations.endPending(pendingOperation);
        }
    };

    const onPolygonCreated = (
        annotation: AnnotationView,
        input: AnnotationCreateInput,
        pendingToken: number
    ) => {
        if (getAnnotations().length === 0) refetchRootCollection();
        pendingPolygons.created(pendingToken, annotation.sample_id);
        addAnnotationCreateToUndoStack({
            annotation,
            addReversibleAction,
            deleteAnnotation: (annotationId, annotationType, options) =>
                deleteAnnotation(annotationId, annotationType, undefined, options),
            refetch,
            redoWith: { createAnnotation, input }
        });
        refetch();
        // A polygon closed or drawn since then keeps the focus.
        if (!pendingPolygons.isNewest(pendingToken) || context.isDrawing) return;
        setLastCreatedAnnotationId(annotation.sample_id);
        setAnnotationId(annotation.sample_id);
    };

    $effect(() => {
        pendingPolygons.sync(getAnnotations().map((annotation) => annotation.sample_id));
    });

    // A pending polygon and a class request belong to one sample; drop them when the view moves
    // to another.
    // A derived changes only with the value, so a rerun of the getter with the same sample keeps
    // them.
    const sampleId = $derived(getSampleId());
    $effect(() => {
        void sampleId;
        return () => {
            pendingPolygons.clearAll();
            cancelClassRequest();
        };
    });

    onDestroy(pendingOperations.resetPending);

    return { pendingPolygons: pendingPolygons.shapes, createPolygon };
}
