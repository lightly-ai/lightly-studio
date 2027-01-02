import { get } from 'svelte/store';
import { useAnnotationLabelContext, useSettings } from '#lib/hooks/index.ts';
import { stepUpPolygonSelection, type PolygonSelection } from '#lib/utils/index.ts';

interface UsePolygonEscapeKeyParams {
    getSelection: () => PolygonSelection;
    select: (selection: PolygonSelection) => void;
}

interface UsePolygonEscapeKeyReturn {
    /** Escape steps the selection up one level, once per press. Returns whether the key was used. */
    handleKeyDown: (event: KeyboardEvent) => boolean;
}

/** Call it during component init. */
export function usePolygonEscapeKey({
    getSelection,
    select
}: UsePolygonEscapeKeyParams): UsePolygonEscapeKeyReturn {
    const { context: labelContext } = useAnnotationLabelContext();
    const { showAnnotationCardStore } = useSettings();

    const handleKeyDown = (event: KeyboardEvent): boolean => {
        // In the sample view the annotation card steps up, when it is shown. A second step-up would
        // skip a level.
        const cardHandlesEscape =
            !labelContext.isOnAnnotationDetailsView && get(showAnnotationCardStore);
        if (cardHandlesEscape || event.key !== 'Escape') return false;
        const stepUp = stepUpPolygonSelection(getSelection());
        if (stepUp === null) return false;
        // A held key steps up once.
        if (!event.repeat) select(stepUp);
        return true;
    };

    return { handleKeyDown };
}
