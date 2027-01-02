import { render } from '@testing-library/svelte';
import { QueryClient } from '@tanstack/svelte-query';
import { expect, it, vi } from 'vitest';
import type { createWorkspaceController } from './createWorkspaceController.svelte';
import Harness from './WorkspaceControllerHarness.test.svelte';

const { handleDeleteCuboid } = vi.hoisted(() => ({
    handleDeleteCuboid: vi.fn(async () => undefined)
}));
vi.mock('#lib/hooks/useTickDetails/useTickDetails.ts', () => ({
    useTickDetails: () => ({
        tickDetails: {
            data: {
                annotations: [
                    {
                        sample_id: 'cuboid-1',
                        annotation_collection_id: 'ground-truth',
                        object_track_number: 1
                    }
                ]
            }
        }
    })
}));
vi.mock('./useWorkspacePresentation/useWorkspacePresentation.svelte', () => ({
    useWorkspacePresentation: () => ({ isEditingMode: true })
}));
vi.mock('./useWorkspacePlayback/useWorkspacePlayback.svelte', () => ({
    useWorkspacePlayback: () => ({})
}));
vi.mock('./useWorkspaceSceneData/useWorkspaceSceneData.svelte', () => ({
    useWorkspaceSceneData: () => ({})
}));
// The scene has no cuboids until the point cloud of the tick loads.
vi.mock('./useWorkspaceEditing/useWorkspaceEditing.svelte', () => ({
    useWorkspaceEditing: () => ({
        annotations: [],
        selectedCuboidId: 'cuboid-1',
        handleDeleteCuboid
    })
}));

it('does not delete a locked cuboid that the scene does not show yet', () => {
    let controller!: ReturnType<typeof createWorkspaceController>;
    const client = new QueryClient({ defaultOptions: { queries: { enabled: false } } });
    render(Harness, { client, onCreate: (created) => (controller = created) });
    const cuboid = {
        id: 'cuboid-1',
        annotationSourceId: 'ground-truth',
        trackId: 'track-1',
        trackNumber: 1
    };
    const pressDelete = () =>
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Delete', cancelable: true }));

    controller.locks.toggleLock(cuboid);
    pressDelete();
    expect(handleDeleteCuboid).not.toHaveBeenCalled();

    controller.locks.toggleLock(cuboid);
    pressDelete();
    expect(handleDeleteCuboid).toHaveBeenCalledExactlyOnceWith('cuboid-1');
});
