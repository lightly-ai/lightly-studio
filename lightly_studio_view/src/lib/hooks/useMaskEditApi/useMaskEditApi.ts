import { useQueryClient } from '@tanstack/svelte-query';
import { AnnotationType, type AnnotationCreateInput } from '#lib/api/lightly_studio_local/index.ts';
import {
    readAnnotationCollectionsOptions,
    readAnnotationLabelsOptions
} from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import {
    useCreateAnnotation,
    useCreateLabel,
    useDeleteAnnotation,
    useUpdateAnnotationsMutation
} from '#lib/hooks/index.ts';
import { buildAnnotationRestoreInput, createLabelIdLookup } from '#lib/services/index.ts';
import type {
    AnnotationOrigin,
    EncodedMask,
    MaskEditApi
} from '#lib/services/maskEditStore/index.ts';

interface MaskEditScope {
    collectionId: string;
    datasetId: string;
}

type LabelIdLookup = ReturnType<typeof createLabelIdLookup>;

// Each request passes the collection of its scope, so the hooks never use their default.
const noDefaultCollection = (): string => {
    throw new Error('Pass the collection of the mask edit scope.');
};

/**
 * Returns the function that gives the server calls of one mask edit store, bound to the
 * collection and dataset of its sample. Call it during component init.
 */
export const useMaskEditApi = (): ((scope: MaskEditScope) => MaskEditApi) => {
    const queryClient = useQueryClient();
    const hookParams = { getCollectionId: noDefaultCollection };
    const { createLabel } = useCreateLabel(hookParams);
    const { createAnnotation } = useCreateAnnotation(hookParams);
    const { updateAnnotations } = useUpdateAnnotationsMutation(hookParams);
    const { deleteAnnotation } = useDeleteAnnotation(hookParams);

    // One lookup per dataset and collection outlives each store, so overlapping creates in one
    // new class create it once.
    const labelIdLookups = new Map<string, LabelIdLookup>();
    const getLabelIdLookup = ({ collectionId, datasetId }: MaskEditScope): LabelIdLookup => {
        const lookupKey = `${datasetId}\n${collectionId}`;
        const existing = labelIdLookups.get(lookupKey);
        if (existing) return existing;
        const lookup = createLabelIdLookup({
            // Not the cached list: it lacks a class that another component created.
            getLabels: () =>
                queryClient.fetchQuery(
                    readAnnotationLabelsOptions({ path: { collection_id: collectionId } })
                ),
            createLabel: async (className) => {
                const label = await createLabel(
                    { dataset_id: datasetId, annotation_label_name: className },
                    collectionId
                );
                return label.annotation_label_id!;
            },
            getDatasetId: () => datasetId
        });
        labelIdLookups.set(lookupKey, lookup);
        return lookup;
    };

    const buildCreateInput = async (
        origin: AnnotationOrigin,
        mask: EncodedMask,
        scope: MaskEditScope
    ): Promise<AnnotationCreateInput> => {
        const getLabelId = getLabelIdLookup(scope);
        if (origin.kind === 'new') {
            return {
                parent_sample_id: origin.parentSampleId,
                annotation_type: AnnotationType.SEGMENTATION_MASK,
                annotation_label_id: await getLabelId(origin.labelName),
                annotation_collection_name: origin.annotationSource ?? undefined,
                ...buildMaskShapeInput(mask)
            };
        }
        const { annotation } = origin;
        const [labelId, sources] = await Promise.all([
            getLabelId(annotation.annotation_label.annotation_label_name),
            // Not the cached list: it lacks a source that another component created.
            queryClient.fetchQuery(
                readAnnotationCollectionsOptions({ path: { collection_id: scope.collectionId } })
            )
        ]);
        const restoreInput = buildAnnotationRestoreInput(annotation, labelId, sources);
        // A list that started before the source was created lacks it. Without a source name, the
        // server uses the default source, so fail and let the store reload instead.
        if (restoreInput.annotation_collection_name === undefined) {
            throw new Error('The source of the annotation is not in the list of sources.');
        }
        return { ...restoreInput, ...buildMaskShapeInput(mask) };
    };

    return (scope) => ({
        create: async (origin, mask, options) =>
            createAnnotation(await buildCreateInput(origin, mask, scope), {
                ...options,
                collectionId: scope.collectionId
            }),
        update: (annotationId, mask, options) =>
            updateAnnotations(
                [
                    {
                        annotation_id: annotationId,
                        collection_id: scope.collectionId,
                        segmentation_mask: mask.rle,
                        bounding_box: mask.boundingBox
                    }
                ],
                scope.collectionId,
                options
            ),
        remove: (annotationId, annotationType, options) =>
            deleteAnnotation(annotationId, annotationType, scope.collectionId, options)
    });
};

const buildMaskShapeInput = (
    mask: EncodedMask
): Pick<AnnotationCreateInput, 'segmentation_mask' | 'x' | 'y' | 'width' | 'height'> => ({
    segmentation_mask: mask.rle,
    x: mask.boundingBox?.x,
    y: mask.boundingBox?.y,
    width: mask.boundingBox?.width,
    height: mask.boundingBox?.height
});
