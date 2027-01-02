import {
    bulkDeleteAnnotations,
    bulkDeleteAnnotationsByFilter
} from '#lib/api/lightly_studio_local/index.ts';
import {
    readAnnotationLabelsQueryKey,
    readCollectionHierarchyQueryKey
} from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { useInvalidateAnnotationQueries } from '#lib/hooks/useInvalidateAnnotationQueries/index.ts';
import { useReversibleActions } from '#lib/hooks/useReversibleActions.ts';
import { useQueryClient } from '@tanstack/svelte-query';
import { readonly, writable, type Readable } from 'svelte/store';

type BulkDeleteAnnotationsByFilterBody = NonNullable<
    Parameters<typeof bulkDeleteAnnotationsByFilter>[0]['body']
>;

interface SelectAllSnapshot {
    filter: BulkDeleteAnnotationsByFilterBody['filter'];
    size: number;
}

interface BulkDeleteAnnotationsInput {
    collectionId: string;
    rootCollectionId: string;
    selectedIds: Set<string>;
    selectAllSnapshot: SelectAllSnapshot | null;
}

interface BulkDeleteAnnotationsResult {
    data?: Awaited<ReturnType<typeof bulkDeleteAnnotations>>['data'];
    error?: unknown;
}

export interface UseBulkDeleteAnnotations {
    deleteAnnotations: (input: BulkDeleteAnnotationsInput) => Promise<BulkDeleteAnnotationsResult>;
    isPending: Readable<boolean>;
}

const requestBulkDelete = ({
    collectionId,
    selectedIds,
    selectAllSnapshot
}: BulkDeleteAnnotationsInput) => {
    // An unmodified select-all is deleted by its filter, not by a potentially large ID list.
    if (selectAllSnapshot?.size === selectedIds.size) {
        return bulkDeleteAnnotationsByFilter({
            path: { collection_id: collectionId },
            body: { filter: selectAllSnapshot.filter }
        });
    }
    return bulkDeleteAnnotations({
        path: { collection_id: collectionId },
        body: { annotation_ids: [...selectedIds] }
    });
};

export const useBulkDeleteAnnotations = (): UseBulkDeleteAnnotations => {
    const client = useQueryClient();
    const invalidateAnnotationQueries = useInvalidateAnnotationQueries();
    const { invalidateRedo } = useReversibleActions();
    const isPending = writable(false);

    const invalidateQueries = ({ collectionId, rootCollectionId }: BulkDeleteAnnotationsInput) => {
        invalidateAnnotationQueries(collectionId);
        client.invalidateQueries({
            queryKey: readAnnotationLabelsQueryKey({ path: { collection_id: collectionId } })
        });
        client.invalidateQueries({
            queryKey: readCollectionHierarchyQueryKey({ path: { collection_id: rootCollectionId } })
        });
    };

    const deleteAnnotations = async (
        input: BulkDeleteAnnotationsInput
    ): Promise<BulkDeleteAnnotationsResult> => {
        isPending.set(true);
        try {
            const { data, error } = await requestBulkDelete(input);
            if (data) {
                invalidateRedo();
                invalidateQueries(input);
            }
            return { data, error };
        } catch (error) {
            return { error };
        } finally {
            isPending.set(false);
        }
    };

    return { deleteAnnotations, isPending: readonly(isPending) };
};
