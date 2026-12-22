import { AnnotationType, type AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import {
    assignContinuousActionLanes,
    getActionColors
} from '#lib/utils/timelineActions/timelineActions.ts';

/**
 * A time-bounded "event" on a video timeline.
 *
 * Events are derived from classification annotations that carry a temporal
 * span (start/end time in seconds), e.g. ActivityNet-style event annotations
 * added to the video sample itself.
 */
export interface VideoEvent {
    /** Unique id of the event (the annotation's sample id). */
    id: string;
    /** Collection the underlying annotation belongs to (needed to persist edits). */
    annotationCollectionId: string;
    /** Human-readable class label. */
    label: string;
    /** Event start time, in seconds. */
    startTimeS: number;
    /** Event end time, in seconds. */
    endTimeS: number;
    /** Fill color derived deterministically from the label. */
    color: string;
    /** Contrast color for text/borders on top of {@link color}. */
    contrastColor: string;
}

/** A {@link VideoEvent} placed on a horizontal lane to avoid visual overlap. */
export interface LaneAssignedEvent extends VideoEvent {
    /** Zero-based lane (row) index the event was placed in. */
    lane: number;
}

/**
 * Extracts events from a sample's annotations.
 *
 * Keeps only classification annotations that carry a temporal span and maps
 * them into {@link VideoEvent}s sorted by start time.
 */
export function toVideoEvents(annotations: AnnotationView[] = []): VideoEvent[] {
    return annotations
        .flatMap((annotation) => {
            if (annotation.annotation_type !== AnnotationType.CLASSIFICATION) return [];
            // Video spans always have seconds; only MCAP spans can have nanoseconds alone.
            const startTimeS = annotation.temporal_span_details?.start_time_s;
            const endTimeS = annotation.temporal_span_details?.end_time_s;
            if (startTimeS == null || endTimeS == null) return [];
            const label = annotation.annotation_label.annotation_label_name;
            return [
                {
                    id: annotation.sample_id,
                    annotationCollectionId: annotation.annotation_collection_id,
                    label,
                    startTimeS,
                    endTimeS,
                    ...getActionColors(label)
                } satisfies VideoEvent
            ];
        })
        .sort((a, b) => a.startTimeS - b.startTimeS);
}

/**
 * Assigns each event to a lane, so overlapping events stack into separate rows instead of
 * hiding one another.
 *
 * @returns The events annotated with a `lane` index and the total lane count.
 */
export function assignEventLanes(events: VideoEvent[]): {
    events: LaneAssignedEvent[];
    laneCount: number;
} {
    const { actions, laneCount } = assignContinuousActionLanes(
        events.map((event) => ({ ...event, start: event.startTimeS, end: event.endTimeS }))
    );
    return { events: actions, laneCount };
}
