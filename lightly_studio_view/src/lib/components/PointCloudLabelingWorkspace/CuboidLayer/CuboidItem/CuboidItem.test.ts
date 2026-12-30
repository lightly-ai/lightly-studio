import { fireEvent, render, screen } from '@testing-library/svelte';
import type { Snippet } from 'svelte';
import { get } from 'svelte/store';
import { describe, expect, it, vi } from 'vitest';
import { createAnnotationFixture } from '#lib/components/PointCloudLabelingWorkspace/domain/domain.testHelpers.ts';
import CuboidLayer from '../CuboidLayer.svelte';
import { createCuboidTransformState } from '../cuboidTransformState';

vi.mock('@threlte/core', () => ({
    T: {
        Group: (anchor: unknown, { children }: { children: (anchor: unknown) => Snippet }) =>
            children(anchor)
    },
    useThrelte: () => ({ renderer: { domElement: document.createElement('canvas') } })
}));
vi.mock('@threlte/extras', () => ({ interactivity: () => {} }));
vi.mock('../CuboidDraft', () => ({ CuboidDraftTarget: () => {} }));
vi.mock('../CuboidVisual.svelte', () => ({ default: () => {} }));
vi.mock('../CuboidGizmo.svelte', () => import('./CuboidHandleMock.test.svelte'));
vi.mock('../CuboidFaceResize', async () => ({
    CuboidFaceResize: (await import('./CuboidHandleMock.test.svelte')).default
}));

const annotation = createAnnotationFixture();

function renderSelectedCuboid() {
    const onTransform = vi.fn(async () => true);
    const transforms = createCuboidTransformState({ onTransform });
    transforms.reconcile([annotation]);
    const props = {
        annotationClasses: [],
        groundPlaneBounds: { min: [0, 0, 0], max: [1, 1, 1] },
        transforms,
        cuboids: get(transforms.annotations),
        selectedAnnotationId: annotation.id,
        isEditingMode: true
    } satisfies Parameters<typeof render<typeof CuboidLayer>>[1];
    const { rerender } = render(CuboidLayer, { props });
    return {
        onTransform,
        setLocked: (isLocked: boolean) => rerender({ ...props, isCuboidLocked: () => isLocked })
    };
}

describe('CuboidItem', () => {
    it.each(['translate', 'rotate', 'resize'])(
        'saves a %s edit of the selected cuboid',
        async (handle) => {
            const { onTransform } = renderSelectedCuboid();

            await fireEvent.click(screen.getByRole('button', { name: handle }));

            expect(onTransform).toHaveBeenCalledExactlyOnceWith(
                expect.objectContaining({ annotationId: annotation.id })
            );
        }
    );

    it('cannot be edited while it is locked, and can be edited again after', async () => {
        const { onTransform, setLocked } = renderSelectedCuboid();

        await setLocked(true);
        expect(screen.queryAllByRole('button')).toEqual([]);

        await setLocked(false);
        await fireEvent.click(screen.getByRole('button', { name: 'translate' }));
        expect(onTransform).toHaveBeenCalledOnce();
    });
});
