import { useThrelte } from '@threlte/core';
import { onMount } from 'svelte';
import type { PointBatch } from '#lib/components/PointCloudViewer/index.ts';
import type { ScreenPoint } from '#lib/components/PointCloudLabelingWorkspace/CuboidDraft/index.ts';
import { estimateStrokeGround, selectPointsUnderBrush, type BrushSample } from '../brushSelection';
import { createProjectionCache } from '../projectionCache';
import { getSprayView } from '../sprayView';
import type { SprayCuboid } from '../useSprayCuboid';

interface UseSprayBrushParams {
    getSpray: () => SprayCuboid;
}

interface Stroke {
    pointerId: number;
    /** Ground height of the stroke; undefined until a point is under the brush. */
    groundZ: number | null | undefined;
    points: PointBatch | undefined;
    /** Last painted pointer position. The next sample fills the segment up to the pointer. */
    lastPainted: ScreenPoint | null;
}

/** A pointer position with the point batch and erase mode that were current when it arrived. */
interface PendingPosition extends ScreenPoint {
    points: PointBatch | undefined;
    isErasing: boolean;
}

const POINTER_EVENTS = [
    'pointerdown',
    'pointermove',
    'pointerup',
    'pointercancel',
    'lostpointercapture'
] as const;

/** Selects the points under the brush while the left button drags over the canvas of one viewport. */
export function useSprayBrush({ getSpray }: UseSprayBrushParams): void {
    const { camera, dom, renderer } = useThrelte();
    const canvas = renderer.domElement;
    // The orbit controls capture the pointer on the canvas wrapper on every pointer-down. A capture
    // on the canvas would be replaced, and the drag moves would miss the canvas.
    const pointerTarget = dom;
    const cache = createProjectionCache();
    // Pointer positions since the last sample. A fast zigzag within one frame still paints its path.
    let pendingPositions: PendingPosition[] = [];
    const brush: BrushSample = { center: { x: 0, y: 0 }, radiusPx: 0, groundZ: null };
    let stroke: Stroke | null = null;
    let hasPendingSample = false;
    let frameId = 0;

    function sample(active: Stroke): void {
        const { selection, brushRadius } = getSpray();
        const { points } = selection;
        const queued = pendingPositions;
        pendingPositions = [];
        if (!points || queued.length === 0) return;
        // Positions recorded on another batch do not belong to these points. Keep only the latest
        // pointer position, so the stroke starts again from where the pointer is now.
        const current = queued.filter((target) => target.points === points);
        const targets = current.length > 0 ? current : [{ ...queued[queued.length - 1], points }];
        // A new batch needs its own ground. The previous stroke ground belongs to the old points.
        if (active.points !== points) {
            active.points = points;
            active.groundZ = undefined;
            active.lastPainted = null;
        }
        const stepPx = Math.max(brushRadius, 1);
        for (const target of targets) {
            const stepped = active.lastPainted
                ? positionsAlongSegment(active.lastPainted, target, stepPx)
                : [];
            // A move that stays put still paints, so erase and a new point batch take effect.
            for (const position of stepped.length > 0 ? stepped : [target]) {
                paintAt(active, position, target.isErasing);
            }
            active.lastPainted = target;
        }
    }

    function paintAt(active: Stroke, client: ScreenPoint, isErasing: boolean): void {
        const { selection, brushRadius } = getSpray();
        const { points } = selection;
        if (!points) return;
        const rect = canvas.getBoundingClientRect();
        const projected = cache.get(points, camera.current, rect);
        brush.center.x = client.x - rect.left;
        brush.center.y = client.y - rect.top;
        brush.radiusPx = brushRadius;
        // Null is a known result (no ground found); only undefined asks again.
        if (active.groundZ === undefined) {
            active.groundZ = estimateStrokeGround(points, projected, brush.center, brushRadius);
        }
        if (active.groundZ === undefined) return;
        brush.groundZ = active.groundZ;
        const indices = selectPointsUnderBrush(points, projected, brush);
        if (indices.length === 0) return;
        const mode = isErasing ? 'remove' : 'add';
        selection.apply(indices, mode, getSprayView(camera.current), active.groundZ);
    }

    function queuePointer(event: PointerEvent): void {
        const { selection, isErasing } = getSpray();
        pendingPositions.push({
            x: event.clientX,
            y: event.clientY,
            points: selection.points,
            isErasing
        });
    }

    function samplePending(): void {
        hasPendingSample = false;
        if (stroke) sample(stroke);
    }

    function scheduleSample(): void {
        if (hasPendingSample) return;
        hasPendingSample = true;
        frameId = requestAnimationFrame(samplePending);
    }

    function flushSample(): void {
        if (!hasPendingSample) return;
        cancelAnimationFrame(frameId);
        samplePending();
    }

    function isBrushPress(event: PointerEvent): boolean {
        const isLeftPress = event.button === 0 && isPrimaryButtonDown(event);
        return event.target === canvas && isLeftPress && !hasCameraModifier(event);
    }

    function startStroke(event: PointerEvent): void {
        if (stroke || !isBrushPress(event)) return;
        pendingPositions = [];
        stroke = {
            pointerId: event.pointerId,
            groundZ: undefined,
            points: undefined,
            lastPainted: null
        };
        pointerTarget.setPointerCapture(event.pointerId);
        queuePointer(event);
        sample(stroke);
    }

    function moveStroke(event: PointerEvent): void {
        if (!stroke || event.pointerId !== stroke.pointerId) return;
        // A move with the button up is not part of the stroke. Ending here covers a missed pointerup.
        if (!isPrimaryButtonDown(event)) {
            endStroke(event);
            return;
        }
        queuePointer(event);
        scheduleSample();
    }

    function endStroke(event: PointerEvent): void {
        if (event.pointerId !== stroke?.pointerId) return;
        finishStroke();
    }

    function endStrokeAtRelease(event: PointerEvent): void {
        if (event.pointerId !== stroke?.pointerId) return;
        // A release can land past the last move that was painted.
        queuePointer(event);
        hasPendingSample = true;
        finishStroke();
    }

    function finishStroke(): void {
        flushSample();
        discardStroke();
    }

    function discardStroke(): void {
        if (!stroke) return;
        const { pointerId } = stroke;
        stroke = null;
        pendingPositions = [];
        hasPendingSample = false;
        cancelAnimationFrame(frameId);
        if (pointerTarget.hasPointerCapture(pointerId))
            pointerTarget.releasePointerCapture(pointerId);
    }

    function onPointerEvent(event: Event): void {
        const pointerEvent = event as PointerEvent;
        if (event.type === 'pointerdown') startStroke(pointerEvent);
        else if (event.type === 'pointermove') moveStroke(pointerEvent);
        else if (event.type === 'pointerup') endStrokeAtRelease(pointerEvent);
        else endStroke(pointerEvent);
    }

    onMount(() => {
        for (const type of POINTER_EVENTS) pointerTarget.addEventListener(type, onPointerEvent);
        return () => {
            for (const type of POINTER_EVENTS)
                pointerTarget.removeEventListener(type, onPointerEvent);
            discardStroke();
        };
    });
}

/** OrbitControls pans on a modifier + left-drag, so those pointer-downs belong to the camera. */
function hasCameraModifier(event: PointerEvent): boolean {
    return event.shiftKey || event.ctrlKey || event.metaKey;
}

/** True while the primary button is held. On a move, `button` is -1 even when it stays down. */
function isPrimaryButtonDown(event: PointerEvent): boolean {
    return (event.buttons & 1) === 1;
}

/** Pointer positions from after `from` up to `to`, one brush radius apart. */
function positionsAlongSegment(from: ScreenPoint, to: ScreenPoint, stepPx: number): ScreenPoint[] {
    const offsetX = to.x - from.x;
    const offsetY = to.y - from.y;
    const distance = Math.hypot(offsetX, offsetY);
    const stepCount = Math.ceil(distance / stepPx);
    return Array.from({ length: stepCount }, (_, index) => {
        const fraction = (index + 1) / stepCount;
        return { x: from.x + offsetX * fraction, y: from.y + offsetY * fraction };
    });
}
