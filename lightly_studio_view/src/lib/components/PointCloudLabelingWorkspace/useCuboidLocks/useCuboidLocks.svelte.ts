import type { SequenceTrackView, TickDetailView } from '#lib/api/lightly_studio_local/index.ts';
import { usePostHog } from '#lib/hooks/index.ts';
import type { CuboidAnnotation } from '../domain';

type LockableCuboid = Pick<CuboidAnnotation, 'id' | 'annotationSourceId' | 'trackNumber'>;
/** The fields of a tick annotation that identify its lock. */
export type LockableTickAnnotation = Pick<
    TickDetailView['annotations'][number],
    'sample_id' | 'annotation_collection_id' | 'object_track_number'
>;

interface UseCuboidLocksParams {
    /** Every lock is cleared when this key changes. */
    getResetKey: () => string;
    getCollectionId: () => string | undefined;
}

interface UseCuboidLocksReturn {
    isCuboidLocked: (cuboid: LockableCuboid) => boolean;
    isTickAnnotationLocked: (annotation: LockableTickAnnotation) => boolean;
    isTrackLocked: (
        track: Pick<SequenceTrackView, 'object_track_number' | 'annotation_source_id'>
    ) => boolean;
    /** Locks or unlocks the track of the cuboid. */
    toggleLock: (cuboid: LockableCuboid) => void;
}

// A parent track change gives a track a new ID, but it keeps its number.
const getTrackKey = (sourceId: string, trackNumber: number) => `${sourceId}:track:${trackNumber}`;

const getLockKey = ({ id, annotationSourceId, trackNumber }: LockableCuboid) =>
    trackNumber === null
        ? `${annotationSourceId}:cuboid:${id}`
        : getTrackKey(annotationSourceId, trackNumber);

/**
 * The tracks that the user locked against edits. A lock covers the track on every tick, because
 * interpolation gives the cuboids of a track new IDs. An untracked cuboid locks alone.
 */
export function useCuboidLocks({
    getResetKey,
    getCollectionId
}: UseCuboidLocksParams): UseCuboidLocksReturn {
    const { trackEvent } = usePostHog();
    let lockKeys = $state.raw<ReadonlySet<string>>(new Set());

    $effect(() => {
        getResetKey();
        lockKeys = new Set();
    });

    const isCuboidLocked = (cuboid: LockableCuboid) => lockKeys.has(getLockKey(cuboid));

    return {
        isCuboidLocked,
        isTickAnnotationLocked: (annotation) =>
            isCuboidLocked({
                id: annotation.sample_id,
                annotationSourceId: annotation.annotation_collection_id,
                trackNumber: annotation.object_track_number ?? null
            }),
        isTrackLocked: (track) =>
            lockKeys.has(getTrackKey(track.annotation_source_id, track.object_track_number)),
        toggleLock: (cuboid) => {
            const locked = !isCuboidLocked(cuboid);
            const nextLockKeys = new Set(lockKeys);
            if (locked) nextLockKeys.add(getLockKey(cuboid));
            else nextLockKeys.delete(getLockKey(cuboid));
            lockKeys = nextLockKeys;
            trackEvent('annotation_lock_toggled', {
                collection_id: getCollectionId(),
                annotation_type: 'cuboid_3d',
                locked,
                scope: 'annotation',
                count: 1
            });
        }
    };
}
