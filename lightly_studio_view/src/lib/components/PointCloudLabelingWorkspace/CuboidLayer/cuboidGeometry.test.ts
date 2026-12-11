import { describe, expect, it } from 'vitest';
import {
    computeCuboidVertices,
    createCuboidRectangleGeometry,
    createCuboidWireframeGeometry
} from './cuboidGeometry';

describe('cuboidGeometry', () => {
    it('computes world-space vertices from centre, size, and rotation', () => {
        // 180° around z: x → -x, y → -y, z → z.
        const vertices = computeCuboidVertices([10, -2, 1], [4, 2, 2], [0, 0, 1, 0]);

        expect(vertices.map((vertex) => vertex.toArray())).toEqual([
            [12, -1, 0],
            [8, -1, 0],
            [12, -3, 0],
            [8, -3, 0],
            [12, -1, 2],
            [8, -1, 2],
            [12, -3, 2],
            [8, -3, 2]
        ]);
    });

    it('creates twelve edge line segments from the local cuboid vertices', () => {
        const geometry = createCuboidWireframeGeometry([4, 2, 2]);
        const instanceStart = geometry.getAttribute('instanceStart');

        expect(instanceStart.count).toBe(12);
        expect(geometry.boundingSphere).not.toBeNull();

        geometry.dispose();
    });

    it('preserves all twelve edges', () => {
        const geometry = createCuboidWireframeGeometry([4, 2, 6]);
        const instanceStart = geometry.getAttribute('instanceStart');
        const instanceEnd = geometry.getAttribute('instanceEnd');
        const edges = new Set<string>();

        try {
            for (let i = 0; i < instanceStart.count; i++) {
                const start = [instanceStart.getX(i), instanceStart.getY(i), instanceStart.getZ(i)];
                const end = [instanceEnd.getX(i), instanceEnd.getY(i), instanceEnd.getZ(i)];
                const segment = [start.join(','), end.join(',')].sort().join(':');
                edges.add(segment);
            }
            expect(edges.size).toBe(12);
        } finally {
            geometry.dispose();
        }
    });

    it('adds the line distances that dashed edges need', () => {
        const geometry = createCuboidWireframeGeometry([4, 2, 6]);
        const distanceStart = geometry.getAttribute('instanceDistanceStart');
        const distanceEnd = geometry.getAttribute('instanceDistanceEnd');

        // The first face perimeter is 4 + 2 + 4 + 2 long.
        expect([distanceStart.getX(0), distanceEnd.getX(0)]).toEqual([0, 4]);
        expect([distanceStart.getX(3), distanceEnd.getX(3)]).toEqual([10, 12]);

        geometry.dispose();
    });
});

describe('createCuboidRectangleGeometry', () => {
    it('flattens the depth axis into a four-edge rectangle', () => {
        const geometry = createCuboidRectangleGeometry([4, 2, 6], 0);
        geometry.computeBoundingBox();

        expect(geometry.attributes.instanceStart.count).toBe(4);
        expect(geometry.boundingBox?.min.toArray()).toEqual([0, -1, -3]);
        expect(geometry.boundingBox?.max.toArray()).toEqual([0, 1, 3]);
    });

    it('adds the line distances that dashed edges need', () => {
        const geometry = createCuboidRectangleGeometry([4, 2, 6], 0);

        // Edges along y and z, with lengths 2, 6, 2 and 6.
        expect(geometry.getAttribute('instanceDistanceEnd').getX(3)).toBe(16);

        geometry.dispose();
    });
});
