import type { PolygonEditKind } from '#lib/hooks/index.ts';
import {
    ANNOTATION_LEVEL,
    deletePart,
    deleteVertex,
    type PolygonParts,
    type PolygonSelection
} from '#lib/utils/index.ts';

interface PolygonDeleteEdit {
    next: PolygonParts;
    edit: Extract<PolygonEditKind, 'delete_vertex' | 'delete_part'>;
    /** The selection after the edit. */
    selection: PolygonSelection;
}

/** Deletes the selected vertex or part. Returns null when the annotation itself must be deleted. */
export const getPolygonDeleteEdit = (
    parts: PolygonParts,
    selection: PolygonSelection
): PolygonDeleteEdit | null => {
    if (selection.level === 'annotation') return null;
    const { partIndex } = selection;
    if (selection.level === 'part') {
        const next = deletePart(parts, partIndex);
        if (next === null) return null;
        return { next, edit: 'delete_part', selection: ANNOTATION_LEVEL };
    }
    const next = deleteVertex(parts, partIndex, selection.vertexIndex);
    if (next === null) return null;
    const keepsPart = next.length === parts.length;
    const hasOtherParts = next.length > 1;
    return {
        next,
        edit: 'delete_vertex',
        selection: keepsPart && hasOtherParts ? { level: 'part', partIndex } : ANNOTATION_LEVEL
    };
};
