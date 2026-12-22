import { describe, expect, it } from 'vitest';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import type { PolygonParts } from '#lib/utils/index.ts';
import { applyEditedPolygons, createEditedPolygon } from './editedPolygon';

const createAnnotation = (sampleId: string): AnnotationView =>
    ({
        sample_id: sampleId,
        polygon_details: {
            x: 0,
            y: 0,
            width: 10,
            height: 10,
            polygons: [
                [
                    [0, 0],
                    [10, 0],
                    [10, 10]
                ]
            ]
        }
    }) as AnnotationView;

const parts: PolygonParts = [
    [
        [5, 5],
        [25, 5],
        [25, 35]
    ]
];

describe('createEditedPolygon', () => {
    it('sets the parts and the box that contains them', () => {
        const base = createAnnotation('a');

        const edited = createEditedPolygon(base, parts);

        expect(edited.base).toBe(base);
        expect(edited.parts).toBe(parts);
        expect(edited.displayed).toEqual({
            ...base,
            polygon_details: { x: 5, y: 5, width: 20, height: 30, polygons: parts }
        });
    });
});

describe('applyEditedPolygons', () => {
    it('returns the same displayed object for an annotation that is the base of an entry', () => {
        const base = createAnnotation('a');
        const edited = { a: createEditedPolygon(base, parts) };

        const first = applyEditedPolygons([base], edited);
        const second = applyEditedPolygons([base], edited);

        expect(first[0]).toBe(edited.a.displayed);
        expect(second[0]).toBe(first[0]);
    });

    it('ignores the entry for a new object with the same ID', () => {
        const edited = { a: createEditedPolygon(createAnnotation('a'), parts) };
        const refetched = createAnnotation('a');

        expect(applyEditedPolygons([refetched], edited)[0]).toBe(refetched);
    });

    it('keeps the other objects', () => {
        const base = createAnnotation('a');
        const other = createAnnotation('b');
        const edited = { a: createEditedPolygon(base, parts) };

        const result = applyEditedPolygons([base, other], edited);

        expect(result[1]).toBe(other);
    });
});
