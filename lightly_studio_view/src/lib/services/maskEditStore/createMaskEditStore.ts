import { get, readonly, writable, type Readable } from 'svelte/store';
import { toast } from 'svelte-sonner';
import {
    AnnotationType,
    type CreateAnnotationResponse
} from '#lib/api/lightly_studio_local/index.ts';
import { getCreateLabelErrorMessage, HISTORY_REQUEST } from '#lib/hooks/index.ts';
import { annotationIds, createAnnotationIdMap } from '#lib/services/annotationIdMap.ts';
import { applyStroke } from './applyStroke';
import {
    toCardDeleteEdits,
    type CardRequest,
    type CardRequests,
    type CardResults
} from './cardRequests';
import { createBusyState, type OpenStroke } from './createBusyState';
import { createCachedMasks, type EditableAnnotation } from './createCachedMasks';
import { createLoadState } from './createLoadState';
import { createRequestQueue } from './createRequestQueue';
import { createStrokeHistory } from './createStrokeHistory';
import {
    strokeEntryIdsAfter,
    toCalledRequest,
    toStrokeRequest,
    type MaskRequest,
    type MaskRequestCall
} from './maskRequests';
import { createPendingCreates, isPlaceholderId, newPlaceholderId } from './pendingCreates';
import { toOrderedEdits, type StrokeTarget } from './strokeEdits';
import { toStrokeChanges } from './strokeHistoryEntry';
import { createUnsentCardDeletes } from './unsentCardDeletes';
import type {
    AnnotationOrigin,
    AnnotationsCache,
    MaskEdit,
    MaskEditApi,
    MaskEdits,
    MaskStroke,
    NewAnnotation,
    PixelMask,
    StrokeEdit
} from './types';

/** Opaque; from `beginStroke`. */
export type StrokeStart = number;

interface StrokeInputBase {
    stroke: MaskStroke;
    /** What `beginStroke` returned at pointer down. */
    start: StrokeStart;
    /** The open stroke this hands over, if any. `stroke` closes it; when it is already closed,
     *  `stroke` sends nothing and returns `none`. */
    open?: OpenStroke;
    lockedIds: ReadonlySet<string>;
    trimsOthers: boolean;
}

export type StrokeInput = StrokeInputBase &
    (
        | { targetId: string }
        /** No annotation is selected, so the stroke creates one or joins a create. */
        | { targetId: null; newAnnotation: NewAnnotation }
    );

export type StrokeOutcome =
    /** A placeholder ID for a create. */
    | { kind: 'applied'; annotationId: string }
    | { kind: 'deleted'; annotationId: string }
    | { kind: 'none' }
    | { kind: 'invalid' }
    | { kind: 'refused' };

export interface MaskEditStore {
    edits: Readable<MaskEdits>;
    /** True while a stroke is open or a request is queued or in flight. */
    isBusy: Readable<boolean>;
    /** Resolves once the store is idle: no open stroke and an empty request queue, also counting
     *  strokes and requests added while it waits; at once when it is idle. */
    whenIdle(): Promise<void>;
    /** The pixel mask in `edits`, else the cached mask from `cache.annotations()` decoded; null when deleted or absent. */
    currentMask(annotationId: string): PixelMask | null;
    /** Called by a tool at pointer down. */
    beginStroke(): StrokeStart;
    /** Called by a tool at pointer up when the hand-over waits for the class list or the picker. */
    openStroke(): OpenStroke;
    stroke(input: StrokeInput): StrokeOutcome;
    /** Card actions: queues the requests behind those already queued, in one synchronous step, and
     *  returns one promise per request, which resolves or rejects with its `send`. A rejection takes
     *  the failure path without the store's toast; a request that the failure drops rejects too.
     *  Accepted before the first load; all reject at once after a failure until its reload, and when
     *  the store is destroyed. */
    queueRequests<T extends unknown[]>(requests: CardRequests<T>): CardResults<T>;
    /** Refuses strokes, undo and card requests. Queued requests still go out. */
    destroy(): void;
    /** True once `destroy` ran. */
    readonly isDestroyed: boolean;
}

interface CreateMaskEditStoreParams {
    size: { width: number; height: number };
    parentSampleId: string;
    api: MaskEditApi;
    cache: AnnotationsCache;
    /**
     * Called when a create returns, unless the store is destroyed or the annotation deleted. Must
     * not throw: it runs inside the request, so a throw turns a saved create into a failed request.
     */
    onCreated: (placeholderId: string, annotation: CreateAnnotationResponse) => void;
}

const NONE: StrokeOutcome = { kind: 'none' };
const REFUSED: StrokeOutcome = { kind: 'refused' };
const INVALID_MASK_MESSAGE = 'Invalid segmentation mask';
const SAVE_FAILED_MESSAGE = 'Failed to save the segmentation mask. Please try again.';
const CARD_REFUSED_MESSAGE = 'The mask edit store refuses card requests now.';

export function createMaskEditStore({
    size,
    parentSampleId,
    api,
    cache,
    onCreated
}: CreateMaskEditStoreParams): MaskEditStore {
    const edits = writable<Map<string, MaskEdit>>(new Map());
    const queue = createRequestQueue<MaskRequest>({
        send: sendRequest,
        onFailure: handleFailure,
        onEmpty: handleQueueEmpty
    });
    /** The new ID of each annotation that this store created or re-created: a placeholder whose
     *  create returned, or an annotation that an undo re-created. */
    const ownIds = createAnnotationIdMap();
    const cachedMasks = createCachedMasks({
        cache,
        size,
        isReplaced: (annotationId) => ownIds.resolve(annotationId) !== annotationId
    });
    const pendingCreates = createPendingCreates();
    const unsentCardDeletes = createUnsentCardDeletes(resolveId);
    const busyState = createBusyState(() => queue.isEmpty());
    let isDestroyed = false;
    const history = createStrokeHistory({
        size,
        resolveId,
        currentMask,
        isDeletedByCard,
        queueEdits,
        acceptsUndo: () => loadState.acceptsStrokes() && !isDestroyed,
        onUndoRefused: reloadUnlessDestroyed
    });
    const loadState = createLoadState({
        cache,
        isQueueEmpty: () => queue.isEmpty(),
        dropEdits: () => {
            // Before `edits.set`: the clear notifies no one, so the subscribers of `edits` would
            // read a stale mark.
            unsentCardDeletes.clear();
            edits.set(new Map());
        }
    });

    async function sendRequest(request: MaskRequest): Promise<void> {
        const result = await callApi(request);
        request.caller?.resolve(result);
    }

    async function callApi(request: MaskRequestCall): Promise<unknown> {
        if (request.kind === 'card') return sendCardRequest(request.send, request.deletes);
        if (request.kind === 'update') {
            return api.update(resolveId(request.annotationId), request.mask, HISTORY_REQUEST);
        }
        if (request.kind === 'remove') return removeAnnotation(resolveId(request.annotationId));
        const created = await api.create(request.origin, request.mask, HISTORY_REQUEST);
        if (request.kind === 'create') handleCreated(request.annotationId, created);
        else handleRecreated(resolveId(request.annotationId), created.sample_id, request.origin);
    }

    /** The delete mark moves to the ID that the delete removes, so a later re-create keeps its new ID. */
    function sendCardRequest(send: () => Promise<unknown>, deletes?: string): Promise<unknown> {
        if (deletes !== undefined) {
            const deletedId = unsentCardDeletes.markSent(deletes);
            edits.set(new Map([...get(edits), [deletedId, { kind: 'deleted', origin: null }]]));
        }
        return send();
    }

    async function removeAnnotation(annotationId: string): Promise<void> {
        // Its create was sent before and returned no ID, so the server has nothing to delete.
        if (isPlaceholderId(annotationId)) return;
        return api.remove(annotationId, AnnotationType.SEGMENTATION_MASK, HISTORY_REQUEST);
    }

    /** The current ID: a placeholder follows its create, and other undo entries can re-create an
     *  annotation with a new ID. */
    function resolveId(annotationId: string): string {
        return annotationIds.resolve(ownIds.resolve(annotationId));
    }

    function handleCreated(placeholderId: string, created: CreateAnnotationResponse): void {
        const annotationId = created.sample_id;
        pendingCreates.markReturned(placeholderId, annotationId);
        renameAnnotation(placeholderId, annotationId);
        // A late create must not move the selection.
        const isDeleted = get(edits).get(annotationId)?.kind === 'deleted';
        if (!isDestroyed && !isDeleted) onCreated(placeholderId, created);
    }

    /** The server no longer has the previous ID, but the cache keeps it until a load: its mark
     *  hides the cached annotation. */
    function handleRecreated(
        previousId: string,
        annotationId: string,
        origin: AnnotationOrigin
    ): void {
        replaceId(previousId, annotationId);
        const renamed = withRenamedKey(get(edits), previousId, annotationId);
        edits.set(new Map([...renamed, [previousId, { kind: 'deleted', origin }]]));
    }

    function renameAnnotation(previousId: string, annotationId: string): void {
        replaceId(previousId, annotationId);
        edits.set(withRenamedKey(get(edits), previousId, annotationId));
    }

    function replaceId(previousId: string, annotationId: string): void {
        ownIds.replace(previousId, annotationId);
        annotationIds.replace(previousId, annotationId);
    }

    /** The queue is empty afterwards, so `onEmpty` follows at once and reloads. */
    function handleFailure(failed: MaskRequest, error: unknown): void {
        const dropped = queue.dropPending();
        for (const request of [failed, ...dropped]) request.caller?.reject(error);
        // The strokes before the failed one are saved, and none after it reached the server.
        history.removeEntries(strokeEntryIdsAfter(failed, dropped));
        pendingCreates.clear();
        loadState.markFailed();
        // An undo, a redo or a card action shows its own toast.
        if (failed.caller === null) {
            toast.error(getCreateLabelErrorMessage(error, SAVE_FAILED_MESSAGE));
        }
    }

    function handleQueueEmpty(): void {
        loadState.markQueueEmpty();
        busyState.refresh();
    }

    function currentMask(annotationId: string): PixelMask | null {
        if (unsentCardDeletes.deletes(annotationId)) return null;
        const edit = get(edits).get(annotationId);
        if (edit !== undefined) return edit.kind === 'mask' ? edit.pixels : null;
        return cachedMasks.mask(annotationId);
    }

    /** A card delete is queued for it, or sent and not replaced by a reload yet. Only the mark of
     *  a card delete has no origin. */
    function isDeletedByCard(annotationId: string): boolean {
        if (unsentCardDeletes.deletes(annotationId)) return true;
        const edit = get(edits).get(annotationId);
        return edit?.kind === 'deleted' && edit.origin === null;
    }

    /** Each segmentation annotation that has a current mask, with its mask, encoding and origin. */
    function editableAnnotations(): Map<string, EditableAnnotation> {
        const editable = cachedMasks.editable();
        for (const [id, edit] of get(edits)) {
            if (edit.kind === 'deleted') {
                editable.delete(id);
                continue;
            }
            editable.set(id, { mask: edit.pixels, encoded: edit.encoded, origin: edit.origin });
        }
        for (const id of unsentCardDeletes.currentIds()) editable.delete(id);
        return editable;
    }

    /** Writes the edits into `edits` and queues the requests. */
    function queueEdits(orderedEdits: [string, MaskEdit][], requests: MaskRequest[]): void {
        loadState.markQueued();
        edits.set(new Map([...get(edits), ...orderedEdits]));
        for (const [id, edit] of orderedEdits) {
            if (edit.kind === 'deleted') pendingCreates.remove(id);
        }
        queue.push(requests);
        busyState.refresh();
    }

    /** Queues one request for each edit, in the given order. A new target gets a create. */
    function queueStrokeEdits(
        orderedEdits: [string, StrokeEdit][],
        target: StrokeTarget,
        entryId: string
    ): void {
        const createdId = target.newOrigin === null ? null : target.id;
        queueEdits(
            orderedEdits,
            orderedEdits.map(([id, edit]) => toStrokeRequest(id, edit, createdId, entryId))
        );
        if (target.newOrigin !== null) pendingCreates.add(target.newOrigin, target.id);
    }

    /** The selected annotation, else the create that the stroke joins, else a new annotation. */
    function strokeTarget(input: StrokeInput): StrokeTarget {
        if (input.targetId !== null) return { id: input.targetId, newOrigin: null };
        const joinedId = pendingCreates.joinableId(input.newAnnotation, input.start);
        if (joinedId !== null) return { id: joinedId, newOrigin: null };
        return {
            id: newPlaceholderId(),
            newOrigin: { kind: 'new', parentSampleId, ...input.newAnnotation }
        };
    }

    function applyAndQueue(input: StrokeInput): StrokeOutcome {
        const target = strokeTarget(input);
        const editable = editableAnnotations();
        const result = applyStroke({
            stroke: input.stroke,
            target: { id: target.id, isNew: target.newOrigin !== null },
            masks: new Map([...editable].map(([id, { mask }]) => [id, mask])),
            lockedIds: input.lockedIds,
            trimsOthers: input.trimsOthers
        });
        if (result.kind === 'none') return NONE;
        if (result.kind === 'invalid') {
            toast.error(INVALID_MASK_MESSAGE);
            return result;
        }

        const orderedEdits = toOrderedEdits({ size, after: result.after, editable, target });
        const entryId = history.addEntry(toStrokeChanges(orderedEdits, editable));
        queueStrokeEdits(orderedEdits, target, entryId);
        const isTargetDeleted = result.after.get(target.id) === null;
        return { kind: isTargetDeleted ? 'deleted' : 'applied', annotationId: target.id };
    }

    function strokeOutcome(input: StrokeInput): StrokeOutcome {
        if (input.open?.isClosed) return NONE;
        if (isDestroyed) return REFUSED;
        if (!loadState.acceptsStrokes()) {
            loadState.reloadForRefusal();
            return REFUSED;
        }
        return applyAndQueue(input);
    }

    /** A failed reload must not refuse edits for good. A destroyed store never accepts them again. */
    function reloadUnlessDestroyed(): void {
        if (!isDestroyed) loadState.reloadForRefusal();
    }

    function queueRequests<T extends unknown[]>(requests: CardRequests<T>): CardResults<T> {
        const cardRequests: CardRequest<unknown>[] = requests;
        if (isDestroyed || !loadState.acceptsCardRequests()) {
            reloadUnlessDestroyed();
            const refusal = () => Promise.reject(new Error(CARD_REFUSED_MESSAGE));
            return cardRequests.map(refusal) as CardResults<T>;
        }
        const called = cardRequests.map(({ send, deletes }) =>
            toCalledRequest({ kind: 'card', send, deletes })
        );
        // Nothing queued means no `onEmpty`, which would keep the edits for good.
        if (called.length > 0) {
            unsentCardDeletes.add(cardRequests.flatMap(({ deletes }) => deletes ?? []));
            queueEdits(
                toCardDeleteEdits(cardRequests),
                called.map(({ request }) => request)
            );
        }
        return called.map(({ done }) => done) as CardResults<T>;
    }

    return {
        edits: readonly(edits),
        isBusy: busyState.isBusy,
        whenIdle: busyState.whenIdle,
        currentMask,
        beginStroke: () => pendingCreates.returnCount(),
        openStroke: busyState.openStroke,
        queueRequests,
        stroke(input) {
            try {
                return strokeOutcome(input);
            } finally {
                // Close only after the requests are queued, so the store doesn't turn idle between.
                input.open?.close();
            }
        },
        destroy() {
            isDestroyed = true;
            loadState.stop();
        },
        get isDestroyed() {
            return isDestroyed;
        }
    };
}

/** Keeps the entry order, so `edits` keeps its order too. */
function withRenamedKey<T>(map: Map<string, T>, oldKey: string, newKey: string): Map<string, T> {
    return new Map([...map].map(([key, value]) => [key === oldKey ? newKey : key, value]));
}
