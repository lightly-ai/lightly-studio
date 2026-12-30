import { flushSync } from 'svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useCuboidLocks } from './useCuboidLocks.svelte';

const { trackEvent } = vi.hoisted(() => ({ trackEvent: vi.fn() }));
vi.mock('#lib/hooks/index.ts', async (importOriginal) => ({
    ...((await importOriginal()) as object),
    usePostHog: () => ({ trackEvent })
}));

const cuboid = { id: 'cuboid-1', annotationSourceId: 'ground-truth', trackNumber: 1 };
const track = { annotation_source_id: 'ground-truth', object_track_number: 1 };

let dispose = () => {};
beforeEach(() => trackEvent.mockClear());
afterEach(() => dispose());

function setup() {
    let sequenceId = $state('sequence-1');
    let locks!: ReturnType<typeof useCuboidLocks>;
    dispose = $effect.root(() => {
        locks = useCuboidLocks({
            getResetKey: () => sequenceId,
            getCollectionId: () => 'collection-1'
        });
    });
    flushSync();
    return {
        locks,
        openSequence: (id: string) => {
            sequenceId = id;
            flushSync();
        }
    };
}

describe('useCuboidLocks', () => {
    it('locks every cuboid of the track, also one with a new ID', () => {
        const { locks } = setup();
        const interpolatedAgain = { ...cuboid, id: 'cuboid-2' };

        locks.toggleLock(cuboid);
        expect(locks.isCuboidLocked(interpolatedAgain)).toBe(true);
        expect(locks.isTrackLocked(track)).toBe(true);

        locks.toggleLock(interpolatedAgain);
        expect(locks.isCuboidLocked(cuboid)).toBe(false);
        expect(locks.isTrackLocked(track)).toBe(false);
    });

    it('keeps the lock when a parent change gives the track a new ID', () => {
        const { locks } = setup();
        const annotation = {
            sample_id: 'cuboid-1',
            annotation_collection_id: 'ground-truth',
            object_track_number: 1
        };
        locks.toggleLock({ ...cuboid, trackId: 'track-old' } as typeof cuboid);

        expect(locks.isCuboidLocked({ ...cuboid, trackId: 'track-new' } as typeof cuboid)).toBe(
            true
        );
        expect(locks.isTickAnnotationLocked(annotation)).toBe(true);
    });

    it('does not lock the same track in another source', () => {
        const { locks } = setup();

        locks.toggleLock(cuboid);

        expect(locks.isCuboidLocked({ ...cuboid, annotationSourceId: 'predictions' })).toBe(false);
        expect(locks.isTrackLocked({ ...track, annotation_source_id: 'predictions' })).toBe(false);
    });

    it('locks an untracked cuboid alone', () => {
        const { locks } = setup();
        const untracked = { ...cuboid, trackNumber: null };

        locks.toggleLock(untracked);

        expect(locks.isCuboidLocked(untracked)).toBe(true);
        expect(locks.isCuboidLocked({ ...untracked, id: 'cuboid-2' })).toBe(false);
    });

    it('clears the locks when the sequence changes', () => {
        const { locks, openSequence } = setup();
        locks.toggleLock(cuboid);

        openSequence('sequence-2');

        expect(locks.isCuboidLocked(cuboid)).toBe(false);
    });

    it('tracks each toggle', () => {
        const { locks } = setup();
        const properties = {
            collection_id: 'collection-1',
            annotation_type: 'cuboid_3d',
            scope: 'annotation',
            count: 1
        };

        locks.toggleLock(cuboid);
        locks.toggleLock(cuboid);

        expect(trackEvent.mock.calls).toEqual([
            ['annotation_lock_toggled', { ...properties, locked: true }],
            ['annotation_lock_toggled', { ...properties, locked: false }]
        ]);
    });
});
