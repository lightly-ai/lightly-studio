import { render } from '@testing-library/svelte';
import type { Snippet } from 'svelte';
import { get } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { createAnnotationFixture } from '#lib/components/PointCloudLabelingWorkspace/domain/domain.testHelpers.ts';
import CuboidLayer from '../CuboidLayer.svelte';
import { createCuboidTransformState } from '../cuboidTransformState';

const { handles } = vi.hoisted(() => ({ handles: [] as string[] }));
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
vi.mock('../CuboidGizmo.svelte', () => ({
    default: (_anchor: unknown, { mode }: { mode: string }) => handles.push(mode)
}));
vi.mock('../CuboidFaceResize', () => ({ CuboidFaceResize: () => handles.push('resize') }));

const annotation = createAnnotationFixture();

function renderSelectedCuboid(isCuboidLocked?: () => boolean) {
    const transforms = createCuboidTransformState({ onTransform: async () => true });
    transforms.reconcile([annotation]);
    render(CuboidLayer, {
        props: {
            annotationClasses: [],
            groundPlaneBounds: { min: [0, 0, 0], max: [1, 1, 1] },
            transforms,
            cuboids: get(transforms.annotations),
            selectedAnnotationId: annotation.id,
            isEditingMode: true,
            isCuboidLocked
        }
    });
}

beforeEach(() => {
    handles.length = 0;
});

describe('CuboidItem', () => {
    it('shows the edit handles of the selected cuboid', () => {
        renderSelectedCuboid();

        expect(handles).toEqual(['translate', 'rotate', 'resize']);
    });

    it('shows no edit handles while the selected cuboid is locked', () => {
        renderSelectedCuboid(() => true);

        expect(handles).toEqual([]);
    });
});
