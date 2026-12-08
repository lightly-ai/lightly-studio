import { describe, expect, it } from 'vitest';
import type { TickDetailView } from '$lib/api/lightly_studio_local/types.gen';
import { tickAnnotationsToLines } from './tickAnnotationsToLines';

type Annotation = TickDetailView['annotations'][number];

describe('tickAnnotationsToLines', () => {
    it('maps line annotations to flat segment positions and skips other annotations', () => {
        const lines = {
            sample_id: 'lines-1',
            annotation_label: { annotation_label_name: 'left_hand' },
            lines_3d_details: {
                frame_id: 'pelvis',
                segments: [
                    [
                        [1, 2, 3],
                        [4, 5, 6]
                    ]
                ]
            }
        } as Annotation;
        const cuboid = { sample_id: 'cuboid-1', lines_3d_details: null } as Annotation;

        expect(tickAnnotationsToLines([lines, cuboid])).toEqual([
            {
                id: 'lines-1',
                frameId: 'pelvis',
                annotationClassId: 'left_hand',
                positions: Float32Array.from([1, 2, 3, 4, 5, 6])
            }
        ]);
    });
});
