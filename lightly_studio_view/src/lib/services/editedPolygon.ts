import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import { getPartsBox, type PolygonParts } from '#lib/utils/index.ts';

/** `displayed` is `base` with the parts and their box, built once per write, so the displayed list keeps one object per entry. */
export interface EditedPolygon {
    base: AnnotationView;
    parts: PolygonParts;
    displayed: AnnotationView;
}

/** The parts that the server data does not have yet, by annotation ID. */
export type EditedPolygons = Partial<Record<string, EditedPolygon>>;

export const createEditedPolygon = (base: AnnotationView, parts: PolygonParts): EditedPolygon => ({
    base,
    parts,
    displayed: { ...base, polygon_details: { ...getPartsBox(parts), polygons: parts } }
});

/** Replaces each annotation whose entry has it as `base` with the entry's `displayed`. Other objects stay the same. */
export const applyEditedPolygons = (
    annotations: AnnotationView[],
    edited: EditedPolygons
): AnnotationView[] =>
    annotations.map((annotation) => {
        const entry = edited[annotation.sample_id];
        return entry?.base === annotation ? entry.displayed : annotation;
    });
