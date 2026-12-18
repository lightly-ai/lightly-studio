import { useAnnotationLabelContext } from '#lib/hooks/index.ts';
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

    const handleKeyDown = (event: KeyboardEvent): boolean => {
        // The sample view steps up through the annotation card. A second step-up would skip a level.
        if (!labelContext.isOnAnnotationDetailsView || event.key !== 'Escape') return false;
        const stepUp = stepUpPolygonSelection(getSelection());
        if (stepUp === null) return false;
        // A held key steps up once.
        if (!event.repeat) select(stepUp);
        return true;
    };

    return { handleKeyDown };
}
