import type { SequenceTrackView, TrackQualityView } from '$lib/api/lightly_studio_local/types.gen';

export type TrackQualitySelection =
    | { kind: 'none' }
    | { kind: 'untracked' }
    | { kind: 'track'; track: SequenceTrackView; quality: TrackQualityView | undefined };

/** Finds the track of the selected cuboid and the track quality of the same annotation source. */
export function selectTrackQuality({
    selectedCuboidId,
    tracks,
    quality
}: {
    selectedCuboidId: string | null;
    tracks: readonly SequenceTrackView[];
    quality: readonly TrackQualityView[];
}): TrackQualitySelection {
    if (selectedCuboidId === null) return { kind: 'none' };
    const track = tracks.find((candidate) =>
        candidate.annotations.some((annotation) => annotation.annotation_id === selectedCuboidId)
    );
    if (!track) return { kind: 'untracked' };
    const trackQuality = quality.find(
        (candidate) =>
            candidate.object_track_id === track.object_track_id &&
            candidate.annotation_source_id === track.annotation_source_id
    );
    return { kind: 'track', track, quality: trackQuality };
}
