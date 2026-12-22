import { onDestroy, untrack } from 'svelte';
import { derived, get, readonly, writable, type Readable } from 'svelte/store';
import {
    AnnotationType,
    type CreateAnnotationResponse
} from '#lib/api/lightly_studio_local/index.ts';
import { setMaskEditStoreContext } from '#lib/contexts/maskEditStore.ts';
import { useAnnotationLabelContext } from '#lib/contexts/SampleDetailsAnnotation.svelte.ts';
import {
    useCollectionWithChildren,
    useMaskEditApi,
    useReversibleActions
} from '#lib/hooks/index.ts';
import {
    createMaskEditStore,
    MASK_EDIT_UNDO_GROUP_ID,
    type AnnotationsCache,
    type MaskEdits,
    type MaskEditStore
} from '#lib/services/maskEditStore/index.ts';
import { ANNOTATION_DUPLICATE_GROUP_ID } from '#lib/services/addAnnotationCreateToUndoStack.ts';
import { ANNOTATION_DELETE_GROUP_ID } from '#lib/services/addAnnotationDeleteToUndoStack.ts';
import { ANNOTATION_MOVE_GROUP_ID } from '#lib/services/addAnnotationMoveToUndoStack.ts';

// The undo groups whose entries send their requests through the store.
const STORE_UNDO_GROUP_IDS = [
    MASK_EDIT_UNDO_GROUP_ID,
    ANNOTATION_DELETE_GROUP_ID,
    ANNOTATION_MOVE_GROUP_ID,
    ANNOTATION_DUPLICATE_GROUP_ID
];

interface ProvideMaskEditStoreParams {
    /** The cache of the sample's query. A new cache gets a new store. */
    getAnnotationsCache: () => AnnotationsCache;
    getSample: () => { width: number; height: number; sample_id: string };
    getCollectionId: () => string;
    getDatasetId: () => string;
}

/**
 * Makes the mask edit store of the shown sample, shares it by context and returns it. Call it during
 * component init, after the annotation label context exists.
 */
export function provideMaskEditStore({
    getAnnotationsCache,
    getSample,
    getCollectionId,
    getDatasetId
}: ProvideMaskEditStoreParams): Readable<MaskEditStore> {
    const forScope = useMaskEditApi();
    const { context: annotationLabelContext } = useAnnotationLabelContext();
    const { clearReversibleActionsByGroupId } = useReversibleActions();
    const { refetch: refetchRootCollection } = useCollectionWithChildren({
        getCollectionId: getDatasetId
    });

    function createStore(cache: AnnotationsCache): MaskEditStore {
        const { width, height, sample_id } = getSample();
        return createMaskEditStore({
            size: { width, height },
            parentSampleId: sample_id,
            api: forScope({ collectionId: getCollectionId(), datasetId: getDatasetId() }),
            cache,
            onCreated: (_placeholderId, annotation) => selectCreatedAnnotation(annotation, cache)
        });
    }

    function selectCreatedAnnotation(
        annotation: CreateAnnotationResponse,
        cache: AnnotationsCache
    ): void {
        annotationLabelContext.annotationType = AnnotationType.SEGMENTATION_MASK;
        annotationLabelContext.annotationLabel = annotation.annotation_label.annotation_label_name;
        annotationLabelContext.annotationId = annotation.sample_id;
        annotationLabelContext.lastCreatedAnnotationId = annotation.sample_id;
        // The first annotation of a sample changes the root collection; the cache lacks it still.
        if (cache.annotations().length === 0) refetchRootCollection();
    }

    /** An undo can delete the selected annotation. A stroke on a deleted target sends nothing. */
    function clearDeletedSelection(edits: MaskEdits): void {
        const { annotationId } = annotationLabelContext;
        if (!annotationId || edits.get(annotationId)?.kind !== 'deleted') return;
        annotationLabelContext.annotationId = null;
    }

    function destroyStore(store: MaskEditStore): void {
        store.destroy();
        // A destroyed store refuses the undo of its strokes, card deletes, moves and duplicates,
        // and the undo stack can outlive it.
        STORE_UNDO_GROUP_IDS.forEach(clearReversibleActionsByGroupId);
    }

    let storeCache = getAnnotationsCache();
    const current = writable(createStore(storeCache));
    const shared = readonly(current);
    setMaskEditStoreContext(shared);

    // Only a new cache replaces the store, not a reload's new sample: requests may be in flight.
    $effect(() => {
        const cache = getAnnotationsCache();
        if (cache === storeCache) return;
        storeCache = cache;
        untrack(() => {
            destroyStore(get(current));
            current.set(createStore(cache));
        });
    });
    const currentEdits = derived<Readable<MaskEditStore>, MaskEdits>(current, (store, set) =>
        store.edits.subscribe(set)
    );
    const unsubscribeEdits = currentEdits.subscribe(clearDeletedSelection);
    onDestroy(() => {
        unsubscribeEdits();
        destroyStore(get(current));
    });
    return shared;
}
