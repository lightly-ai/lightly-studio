import { drag, type D3DragEvent } from 'd3-drag';
import { select } from 'd3-selection';
import {
    clampDelta,
    clampPoint,
    insertVertex,
    moveVertex,
    translateParts,
    type Point,
    type Polygons
} from './polygonGeometry';

type DragEvent = D3DragEvent<SVGElement, unknown, unknown>;

export interface PolygonSelection {
    // null selects the whole annotation.
    part: number | null;
    vertex: number | null;
}

interface PolygonDragsParams {
    getPolygons: () => Polygons;
    setPolygons: (polygons: Polygons) => void;
    getSelection: () => PolygonSelection;
    setSelection: (selection: PolygonSelection) => void;
    getImage: () => { width: number; height: number };
    onCommit: (polygons: Polygons) => void;
    // A drag starts or stops moving the geometry. The annotation card hides meanwhile.
    onMoveChange: (isMoving: boolean) => void;
}

const readIndex = (node: SVGElement, name: string) => Number(node.dataset[name]);

/** Svelte actions that attach the d3 drags of the polygon handles. */
export const createPolygonDrags = (params: PolygonDragsParams) => {
    const attach = (node: SVGElement, behavior: ReturnType<typeof drag<SVGElement, unknown>>) => {
        select(node).call(behavior);
        return { destroy: () => select(node).on('.drag', null) };
    };

    const dragVertexTo = (node: SVGElement, startPolygons: Polygons, event: DragEvent) => {
        const point = clampPoint([event.x, event.y], params.getImage());
        const part = readIndex(node, 'part');
        params.setPolygons(moveVertex(startPolygons, part, readIndex(node, 'vertex'), point));
    };

    const vertexDrag = (node: SVGElement) => {
        let startPolygons: Polygons = [];
        let moved = false;
        return attach(
            node,
            drag<SVGElement, unknown>()
                .on('start', () => {
                    startPolygons = params.getPolygons();
                    moved = false;
                    const part = readIndex(node, 'part');
                    params.setSelection({ part, vertex: readIndex(node, 'vertex') });
                })
                .on('drag', (event: DragEvent) => {
                    if (!moved) params.onMoveChange(true);
                    moved = true;
                    dragVertexTo(node, startPolygons, event);
                })
                .on('end', () => {
                    if (!moved) return;
                    params.onMoveChange(false);
                    params.onCommit(params.getPolygons());
                })
        );
    };

    const splitPointDrag = (node: SVGElement) => {
        let startPolygons: Polygons = [];
        let inserted = false;
        return attach(
            node,
            drag<SVGElement, unknown>()
                .on('start', () => {
                    inserted = false;
                })
                .on('drag', (event: DragEvent) => {
                    const part = readIndex(node, 'part');
                    const afterIndex = readIndex(node, 'vertex');
                    if (!inserted) {
                        startPolygons = insertVertex(params.getPolygons(), part, afterIndex, [
                            event.x,
                            event.y
                        ]);
                        params.setSelection({ part, vertex: afterIndex + 1 });
                        params.onMoveChange(true);
                        inserted = true;
                    }
                    const point = clampPoint([event.x, event.y], params.getImage());
                    params.setPolygons(moveVertex(startPolygons, part, afterIndex + 1, point));
                })
                .on('end', () => {
                    if (!inserted) return;
                    params.onMoveChange(false);
                    params.onCommit(params.getPolygons());
                })
        );
    };

    // Drag moves the selected part, or every part when the annotation is selected.
    // A click selects the part, and a click on the selected part selects the annotation again.
    const partDrag = (node: SVGElement) => {
        let startPolygons: Polygons = [];
        let movedParts: number[] = [];
        let moved = false;
        let startPointer: Point = [0, 0];
        let selectedPartAtStart: number | null = null;
        return attach(
            node,
            drag<SVGElement, unknown>()
                .on('start', (event: DragEvent) => {
                    startPolygons = params.getPolygons();
                    startPointer = [event.x, event.y];
                    moved = false;
                    const part = readIndex(node, 'part');
                    const { part: selectedPart, vertex: selectedVertex } = params.getSelection();
                    selectedPartAtStart = selectedVertex === null ? selectedPart : null;
                    const isAnnotationLevel = params.getSelection().part === null;
                    movedParts = isAnnotationLevel ? startPolygons.map((_, i) => i) : [part];
                    if (!isAnnotationLevel) params.setSelection({ part, vertex: null });
                })
                .on('drag', (event: DragEvent) => {
                    if (!moved) params.onMoveChange(true);
                    moved = true;
                    const delta: Point = [event.x - startPointer[0], event.y - startPointer[1]];
                    const points = movedParts.flatMap((i) => startPolygons[i]);
                    const clamped = clampDelta(points, delta, params.getImage());
                    params.setPolygons(translateParts(startPolygons, movedParts, clamped));
                })
                .on('end', () => {
                    if (moved) {
                        params.onMoveChange(false);
                        params.onCommit(params.getPolygons());
                        return;
                    }
                    const part = readIndex(node, 'part');
                    const isSelectedPart = selectedPartAtStart === part;
                    params.setSelection({ part: isSelectedPart ? null : part, vertex: null });
                })
        );
    };

    return { vertexDrag, splitPointDrag, partDrag };
};
