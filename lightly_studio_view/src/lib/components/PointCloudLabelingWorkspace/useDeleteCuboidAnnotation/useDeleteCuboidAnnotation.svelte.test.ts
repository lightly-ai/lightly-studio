import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import { useDeleteCuboidAnnotation } from './useDeleteCuboidAnnotation.svelte';

const { deleteWithUndo } = vi.hoisted(() => ({ deleteWithUndo: vi.fn() }));

vi.mock('#lib/hooks/index.ts', () => ({
    useDeleteAnnotationWithUndo: () => ({ deleteWithUndo })
}));

const cuboid = { sample_id: 'cuboid-1' } as AnnotationView;

describe('useDeleteCuboidAnnotation', () => {
    const refresh = vi.fn().mockResolvedValue(undefined);

    const setup = () =>
        useDeleteCuboidAnnotation({
            getCollectionId: () => 'collection-1',
            getAnnotations: () => [cuboid],
            refresh
        });

    beforeEach(() => {
        vi.resetAllMocks();
        deleteWithUndo.mockResolvedValue(true);
    });

    it('deletes the cuboid with undo', async () => {
        expect(await setup().handleDeleteCuboid('cuboid-1')).toBe(true);

        expect(deleteWithUndo).toHaveBeenCalledWith(cuboid, refresh);
    });

    it('deletes nothing for an unknown cuboid', async () => {
        expect(await setup().handleDeleteCuboid('other')).toBe(false);

        expect(deleteWithUndo).not.toHaveBeenCalled();
    });
});
