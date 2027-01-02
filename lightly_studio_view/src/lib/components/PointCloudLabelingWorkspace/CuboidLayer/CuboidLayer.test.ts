import { render } from '@testing-library/svelte';
import { get } from 'svelte/store';
import { describe, expect, it, vi } from 'vitest';
import type { PointBatch } from '#lib/components/PointCloudViewer/index.ts';
import { createAnnotationFixture } from '#lib/components/PointCloudLabelingWorkspace/domain/domain.testHelpers.ts';
import { createCuboidAnnotation } from '#lib/components/PointCloudLabelingWorkspace/domain/index.ts';
import { createCuboidTransformState } from './cuboidTransformState';
import { createCuboidRenderItems } from './cuboidRenderItems';
import type { SprayCuboid } from '#lib/components/PointCloudLabelingWorkspace/SprayCuboid/index.ts';
import CuboidLayer from './CuboidLayer.svelte';

vi.mock('@threlte/core', () => ({
    T: { Group: () => {} },
    useThrelte: () => ({ renderer: { domElement: document.createElement('canvas') } })
}));
vi.mock('@threlte/extras', () => ({ interactivity: () => {} }));
vi.mock('./cuboidRenderItems', async (importOriginal) => {
    const actual = await importOriginal<typeof import('./cuboidRenderItems')>();
    return { ...actual, createCuboidRenderItems: vi.fn(actual.createCuboidRenderItems) };
});
const draftTarget = vi.hoisted(() => ({ props: null as Record<string, unknown> | null }));
vi.mock('../CuboidDraft', () => ({
    CuboidDraftTarget: (_anchor: unknown, props: Record<string, unknown>) => {
        draftTarget.props = props;
    }
}));
const brushTarget = vi.hoisted(() => ({ props: null as Record<string, unknown> | null }));
vi.mock('../SprayCuboid', () => ({
    SprayBrushTarget: (_anchor: unknown, props: Record<string, unknown>) => {
        brushTarget.props = props;
    }
}));

const annotation = createAnnotationFixture();
const defaultProps = {
    annotationClasses: [],
    groundPlaneBounds: { min: [0, 0, 0], max: [1, 1, 1] } as const,
    hoveredAnnotationId: annotation.id
};

describe('CuboidLayer hover', () => {
    it('preserves hover through optimistic saves and clears it when annotations change', async () => {
        let finishSave = () => {};
        const transforms = createCuboidTransformState({
            onTransform: () => new Promise<boolean>((resolve) => (finishSave = () => resolve(true)))
        });
        transforms.reconcile([annotation]);
        const onhover = vi.fn();
        const { rerender } = render(CuboidLayer, {
            props: { ...defaultProps, transforms, cuboids: get(transforms.annotations), onhover }
        });
        onhover.mockClear();

        const saving = transforms.commit({
            annotationId: annotation.id,
            frameId: annotation.frameId,
            center: [20, 0, 0],
            size: annotation.size,
            rotation: annotation.rotation
        });
        await rerender({ cuboids: get(transforms.annotations) });
        expect(onhover).not.toHaveBeenCalled();

        finishSave();
        await saving;
        await rerender({ cuboids: get(transforms.annotations) });
        expect(onhover).not.toHaveBeenCalled();

        transforms.reconcile([]);
        await rerender({ cuboids: get(transforms.annotations) });
        expect(onhover).toHaveBeenCalledExactlyOnceWith(null, null);
    });
});

describe('CuboidLayer draft target', () => {
    const transforms = createCuboidTransformState({ onTransform: async () => true });
    const pointBatch = { positions: new Float32Array([0, 0, 0]) } as unknown as PointBatch;

    it('mounts the draft target only for the create-cuboid tool', async () => {
        draftTarget.props = null;
        const props = { ...defaultProps, transforms, cuboids: [], pointBatch };
        const { rerender } = render(CuboidLayer, { props: { ...props, activeTool: 'select' } });
        expect(draftTarget.props).toBeNull();

        await rerender({ activeTool: 'create-cuboid', cameraMode: 'top' });
        expect(draftTarget.props).toMatchObject({
            bounds: defaultProps.groundPlaneBounds,
            cameraMode: 'top',
            batch: pointBatch
        });
    });

    it('forwards the drawn box to onCreateCuboid', () => {
        draftTarget.props = null;
        const onCreateCuboid = vi.fn();
        render(CuboidLayer, {
            props: {
                ...defaultProps,
                transforms,
                cuboids: [],
                pointBatch,
                activeTool: 'create-cuboid',
                onCreateCuboid
            }
        });
        const box = { center: [1, 2, 3], size: [1, 1, 1], yaw: 0 };
        const { onCreateCuboid: forward } = draftTarget.props as unknown as {
            onCreateCuboid: (drawn: typeof box) => void;
        };
        forward(box);
        expect(onCreateCuboid).toHaveBeenCalledExactlyOnceWith(box);
    });
});

describe('CuboidLayer spray target', () => {
    const transforms = createCuboidTransformState({ onTransform: async () => true });
    const spray = { brushRadius: 30 } as unknown as SprayCuboid;
    const props = { ...defaultProps, transforms, cuboids: [], spray };

    it('mounts the brush target instead of the draft target for the spray tool', () => {
        draftTarget.props = null;
        brushTarget.props = null;

        render(CuboidLayer, { props: { ...props, activeTool: 'spray-cuboid' } });

        expect(brushTarget.props).toMatchObject({ spray });
        expect(draftTarget.props).toBeNull();
    });

    it('mounts no target for the select tool', () => {
        draftTarget.props = null;
        brushTarget.props = null;

        render(CuboidLayer, { props: { ...props, activeTool: 'select' } });

        expect(brushTarget.props).toBeNull();
        expect(draftTarget.props).toBeNull();
    });
});

describe('CuboidLayer render items', () => {
    it('renders only the cuboids passed in, so hidden cuboids are not drawn', () => {
        const hidden = createCuboidAnnotation({ ...annotation, id: 'annotation-hidden' });
        const transforms = createCuboidTransformState({ onTransform: async () => true });
        transforms.reconcile([annotation, hidden]);
        vi.mocked(createCuboidRenderItems).mockClear();

        render(CuboidLayer, { props: { ...defaultProps, transforms, cuboids: [annotation] } });

        const renderedIds = vi
            .mocked(createCuboidRenderItems)
            .mock.lastCall?.[0].map(({ id }) => id);
        expect(renderedIds).toEqual([annotation.id]);
    });
});
