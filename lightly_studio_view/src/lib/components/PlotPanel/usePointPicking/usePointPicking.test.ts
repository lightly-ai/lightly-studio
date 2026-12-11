import { describe, expect, it, vi } from 'vitest';
import { usePointPicking } from './usePointPicking';

const CLICKED_POINT = [{ x: 0, y: 0, identifier: 'sample-1' }];

// jsdom has no PointerEvent, so a MouseEvent stands in for it.
const pointerDown = (init: MouseEventInit) =>
    new MouseEvent('pointerdown', init) as unknown as PointerEvent;

const setup = (pickedSampleIds: string[] = [], canOpenPoint = () => true) => {
    const commitPickedSampleIds = vi.fn();
    const openPoint = vi.fn();
    const picking = usePointPicking({
        getPickedSampleIds: () => pickedSampleIds,
        getHoveredSampleId: () => 'hovered-sample',
        commitPickedSampleIds,
        canOpenPoint,
        openPoint
    });
    return { ...picking, commitPickedSampleIds, openPoint };
};

describe('usePointPicking', () => {
    it('adds the clicked sample on shift-click and removes a picked one', () => {
        const added = setup(['sample-0']);
        added.onPointerDown(pointerDown({ shiftKey: true }));
        added.onSelection(CLICKED_POINT);
        expect(added.commitPickedSampleIds).toHaveBeenCalledWith(['sample-0', 'sample-1']);

        const removed = setup(['sample-1']);
        removed.onPointerDown(pointerDown({ shiftKey: true }));
        removed.onSelection(CLICKED_POINT);
        expect(removed.commitPickedSampleIds).toHaveBeenCalledWith([]);
    });

    it('does not open the point on shift-click', () => {
        const { onPointerDown, onSelection, openPoint } = setup();
        onPointerDown(pointerDown({ shiftKey: true }));
        onSelection(CLICKED_POINT);
        expect(openPoint).not.toHaveBeenCalled();
    });

    it('opens the clicked point on a plain click and keeps the picks', () => {
        const { onPointerDown, onSelection, openPoint, commitPickedSampleIds } = setup([
            'sample-0'
        ]);
        onPointerDown(pointerDown({}));
        onSelection(CLICKED_POINT);
        expect(openPoint).toHaveBeenCalledWith('sample-1');
        expect(commitPickedSampleIds).not.toHaveBeenCalled();
    });

    it('does not open a point that cannot open', () => {
        const { onPointerDown, onSelection, openPoint } = setup([], () => false);
        onPointerDown(pointerDown({}));
        onSelection(CLICKED_POINT);
        expect(openPoint).not.toHaveBeenCalled();
    });

    it('does nothing on a click with Cmd, Ctrl or Alt', () => {
        const { onPointerDown, onSelection, openPoint, commitPickedSampleIds } = setup();
        onPointerDown(pointerDown({ metaKey: true }));
        onSelection(CLICKED_POINT);
        onPointerDown(pointerDown({ ctrlKey: true }));
        onSelection(CLICKED_POINT);
        onPointerDown(pointerDown({ altKey: true }));
        onSelection(CLICKED_POINT);
        expect(openPoint).not.toHaveBeenCalled();
        expect(commitPickedSampleIds).not.toHaveBeenCalled();
    });

    it('does not open the point on a right or middle click', () => {
        const { onPointerDown, onSelection, openPoint } = setup();
        onPointerDown(pointerDown({ button: 2 }));
        onSelection(CLICKED_POINT);
        onPointerDown(pointerDown({ button: 1 }));
        onSelection(CLICKED_POINT);
        expect(openPoint).not.toHaveBeenCalled();
    });

    it('does nothing on a click on empty space', () => {
        const { onPointerDown, onSelection, openPoint, commitPickedSampleIds } = setup();
        onPointerDown(pointerDown({}));
        onSelection([]);
        expect(openPoint).not.toHaveBeenCalled();
        expect(commitPickedSampleIds).not.toHaveBeenCalled();
    });

    it('treats a shift-drag shorter than 6px as a click on the hovered sample', () => {
        const { onPointerDown, isShortShiftDrag, pickPressedPoint, commitPickedSampleIds } =
            setup();
        onPointerDown(pointerDown({ shiftKey: true, clientX: 10, clientY: 10 }));

        expect(isShortShiftDrag(new MouseEvent('mouseup', { clientX: 14, clientY: 10 }))).toBe(
            true
        );
        expect(isShortShiftDrag(new MouseEvent('mouseup', { clientX: 20, clientY: 10 }))).toBe(
            false
        );
        pickPressedPoint();
        expect(commitPickedSampleIds).toHaveBeenCalledWith(['hovered-sample']);
    });

    it('does not treat a drag without shift as a click', () => {
        const { onPointerDown, isShortShiftDrag } = setup();
        onPointerDown(pointerDown({ shiftKey: false, clientX: 10, clientY: 10 }));
        expect(isShortShiftDrag(new MouseEvent('mouseup', { clientX: 11, clientY: 10 }))).toBe(
            false
        );
    });
});
