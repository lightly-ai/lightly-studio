import { v4 as uuidv4 } from 'uuid';
import type { NewAnnotation } from './types';

const PLACEHOLDER_PREFIX = 'placeholder-';

interface PendingCreate {
    /** The placeholder ID, then the real ID once the create returns. */
    annotationId: string;
    /** The return count just after the create returned; null while it is queued or sent. */
    returnedAt: number | null;
}

export interface PendingCreates {
    /** The number of creates that returned so far. A stroke keeps it as its start. */
    returnCount(): number;
    /** Makes this create the one that strokes in its class and annotation source join. */
    add(newAnnotation: NewAnnotation, placeholderId: string): void;
    /** The ID of the create that a stroke which started at `start` joins, or null. */
    joinableId(newAnnotation: NewAnnotation, start: number): string | null;
    markReturned(placeholderId: string, annotationId: string): void;
    /** Stops strokes from joining the create of this annotation. */
    remove(annotationId: string): void;
    /** Stops strokes from joining any create. */
    clear(): void;
}

/**
 * Tracks the newest create of each class and annotation source. A stroke without a target joins
 * it while it is queued or sent, and also when the stroke started before it returned.
 */
export function createPendingCreates(): PendingCreates {
    const creates = new Map<string, PendingCreate>();
    let returnCount = 0;

    return {
        returnCount: () => returnCount,
        add(newAnnotation, placeholderId) {
            creates.set(keyOf(newAnnotation), { annotationId: placeholderId, returnedAt: null });
        },
        joinableId(newAnnotation, start) {
            const create = creates.get(keyOf(newAnnotation));
            if (create === undefined) return null;
            const isOpenAtStart = create.returnedAt === null || create.returnedAt > start;
            return isOpenAtStart ? create.annotationId : null;
        },
        markReturned(placeholderId, annotationId) {
            returnCount += 1;
            const create = [...creates.values()].find(
                (candidate) => candidate.annotationId === placeholderId
            );
            if (create === undefined) return;
            create.annotationId = annotationId;
            create.returnedAt = returnCount;
        },
        remove(annotationId) {
            for (const [key, create] of creates) {
                if (create.annotationId === annotationId) creates.delete(key);
            }
        },
        clear() {
            creates.clear();
        }
    };
}

function keyOf({ labelName, annotationSource }: NewAnnotation): string {
    return JSON.stringify([labelName, annotationSource]);
}

/** Placeholder IDs are unique across stores, since every store replaces them in `annotationIds`. */
export function newPlaceholderId(): string {
    return `${PLACEHOLDER_PREFIX}${uuidv4()}`;
}

export function isPlaceholderId(annotationId: string): boolean {
    return annotationId.startsWith(PLACEHOLDER_PREFIX);
}
