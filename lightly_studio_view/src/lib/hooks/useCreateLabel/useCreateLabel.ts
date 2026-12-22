import {
    type AnnotationLabelCreate,
    type CreateAnnotationLabelResponse
} from '#lib/api/lightly_studio_local/index.ts';
import { createAnnotationLabelMutation } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { useCanCreateAnnotationClass } from '#lib/hooks/useCanCreateAnnotationClass/useCanCreateAnnotationClass.ts';
import { createMutation } from '@tanstack/svelte-query';

/** Rejected when the class is missing and the user may not create it. */
export class AnnotationClassNotAvailableError extends Error {
    constructor(className: string) {
        super(`Class "${className}" is no longer available. Choose another class.`);
        this.name = 'AnnotationClassNotAvailableError';
    }
}

/** Gives the text to show when `createLabel` fails. */
export const getCreateLabelErrorMessage = (error: unknown, fallback: string): string =>
    error instanceof AnnotationClassNotAvailableError ? error.message : fallback;

export const useCreateLabel = ({ getCollectionId }: { getCollectionId: () => string }) => {
    const mutation = createMutation(() => createAnnotationLabelMutation());
    const canCreateLabel = useCanCreateAnnotationClass();

    // Below editor it sends no request and shows nothing. The caller shows the error.
    const createLabel = async (
        inputs: AnnotationLabelCreate,
        collectionId: string = getCollectionId()
    ): Promise<CreateAnnotationLabelResponse> => {
        if (!canCreateLabel) {
            throw new AnnotationClassNotAvailableError(inputs.annotation_label_name);
        }
        // No per-call callbacks: TanStack drops them when the observer unmounts.
        return mutation.mutateAsync({
            path: { collection_id: collectionId },
            body: inputs
        });
    };

    return {
        createLabel,
        canCreateLabel
    };
};
