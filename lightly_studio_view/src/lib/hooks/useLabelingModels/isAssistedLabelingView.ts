interface IsAssistedLabelingViewParams {
    isOnAnnotationDetailsView: boolean | undefined;
}

// The annotation details view only edits.
export const isAssistedLabelingView = ({
    isOnAnnotationDetailsView
}: IsAssistedLabelingViewParams): boolean => !isOnAnnotationDetailsView;
