import { Matrix4, type Camera } from 'three';

export interface ViewportRect {
    left: number;
    top: number;
    width: number;
    height: number;
}

export interface ScreenProjection {
    /** Writes [x px, y px, view depth m] relative to the viewport's top-left to out[offset..offset+2]; false when the point is behind the camera. */
    project(x: number, y: number, z: number, out: Float32Array, offset: number): boolean;
}

export function createScreenProjection(camera: Camera, viewport: ViewportRect): ScreenProjection {
    const matrix = new Matrix4()
        .multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse)
        .toArray();
    const view = camera.matrixWorldInverse.elements;
    const halfWidth = viewport.width / 2;
    const halfHeight = viewport.height / 2;
    return {
        project(x, y, z, out, offset) {
            const w = matrix[3] * x + matrix[7] * y + matrix[11] * z + matrix[15];
            // An orthographic projection keeps w at 1 behind the camera.
            const depth = -(view[2] * x + view[6] * y + view[10] * z + view[14]);
            if (w <= 0 || depth < 0) return false;
            const ndcX = (matrix[0] * x + matrix[4] * y + matrix[8] * z + matrix[12]) / w;
            const ndcY = (matrix[1] * x + matrix[5] * y + matrix[9] * z + matrix[13]) / w;
            out[offset] = (ndcX + 1) * halfWidth;
            out[offset + 1] = (1 - ndcY) * halfHeight;
            out[offset + 2] = depth;
            return true;
        }
    };
}
