import { onDestroy } from 'svelte';
import { get, type Readable } from 'svelte/store';
import { toast } from 'svelte-sonner';
import type { ReadAnnotationLabelsResponse } from '#lib/api/lightly_studio_local/index.ts';
import { useMaskEditStore } from '#lib/contexts/maskEditStore.ts';
import { useAnnotationLabelContext } from '#lib/contexts/SampleDetailsAnnotation.svelte.ts';
import {
    isAnnotationSourceBlocked,
    resolveStickyClass,
    useAnnotationLabels,
    useStickyClass
} from '#lib/hooks/index.ts';
import type {
    MaskEditStore,
    MaskStroke,
    NewAnnotation,
    OpenStroke,
    PixelMask,
    StrokeInput,
    StrokeOutcome,
    StrokeStart
} from '#lib/services/maskEditStore/index.ts';

/** From `begin`: the store current at pointer down, and its stroke start. */
export interface StrokeHandle {
    store: MaskEditStore;
    start: StrokeStart;
}

interface UseCommitMaskStrokeParams {
    getCollectionId: () => string;
    /** Shows the class picker. Resolves with the picked class, or null when the user cancels. */
    requestLabel: () => Promise<{ label: string } | null>;
}

interface UseCommitMaskStrokeReturn {
    /** Call at pointer down: keeps the current store and calls its `beginStroke`. */
    begin(): StrokeHandle;
    /**
     * Hands the stroke to the store of `handle`, also after the sample changed; a destroyed store
     * refuses it. Synchronous for a selected annotation. Otherwise it opens a stroke on that store
     * while it waits for the class, and closes it when it hands over, the user cancels, or the
     * tool unmounts. Null when the user cancels, a guard stops it, or the tool unmounted.
     */
    commit(
        stroke: MaskStroke,
        handle: StrokeHandle,
        targetId: string | null
    ): StrokeOutcome | null | Promise<StrokeOutcome | null>;
    /** The mask of the annotation in the current store; null for null. It reads the current
     *  store, so call it at pointer down. */
    currentMask(annotationId: string | null): PixelMask | null;
}

const LABELS_LOAD_FAILED_MESSAGE = 'Could not load annotation classes. Please try again.';

/** Hands the strokes of a mask tool to the mask edit store. Call it during component init. */
export function useCommitMaskStroke({
    getCollectionId,
    requestLabel
}: UseCommitMaskStrokeParams): UseCommitMaskStrokeReturn {
    const currentStore = requireMaskEditStore();
    const { context } = useAnnotationLabelContext();
    const { stickyClasses, pickClass } = useStickyClass();
    const labels = useAnnotationLabels(() => ({ collectionId: getCollectionId() }));
    const openStrokes = new Set<OpenStroke>();

    // A picker or a class list that never settles must not keep the store busy.
    onDestroy(() => {
        for (const open of openStrokes) open.close();
        openStrokes.clear();
    });

    function begin(): StrokeHandle {
        const store = get(currentStore);
        return { store, start: store.beginStroke() };
    }

    function strokeInputBase(stroke: MaskStroke, handle: StrokeHandle) {
        return {
            stroke,
            start: handle.start,
            lockedIds: context.lockedAnnotationIds ?? new Set<string>(),
            trimsOthers: !context.isOnAnnotationDetailsView
        };
    }

    function commit(
        stroke: MaskStroke,
        handle: StrokeHandle,
        targetId: string | null
    ): StrokeOutcome | null | Promise<StrokeOutcome | null> {
        if (targetId !== null) {
            return handle.store.stroke({ ...strokeInputBase(stroke, handle), targetId });
        }
        if (isAnnotationSourceBlocked(context)) return null;
        // A closed store refuses the stroke, so no class picker may open for it.
        if (handle.store.isDestroyed) return null;
        return commitNewAnnotation(stroke, handle, context.annotationSource ?? null);
    }

    async function commitNewAnnotation(
        stroke: MaskStroke,
        handle: StrokeHandle,
        annotationSource: string | null
    ): Promise<StrokeOutcome | null> {
        const collectionId = getCollectionId();
        const open = handle.store.openStroke();
        openStrokes.add(open);
        try {
            const labelName = await resolveLabelName(collectionId, open);
            // A closed stroke means the tool unmounted while it waited.
            if (labelName === undefined || open.isClosed) return null;
            const newAnnotation: NewAnnotation = { labelName, annotationSource };
            const input: StrokeInput = {
                ...strokeInputBase(stroke, handle),
                targetId: null,
                newAnnotation,
                open
            };
            return handle.store.stroke(input);
        } finally {
            open.close();
            openStrokes.delete(open);
        }
    }

    /** The class of a new annotation. Undefined, after a toast if needed, when the stroke stops. */
    async function resolveLabelName(
        collectionId: string,
        open: OpenStroke
    ): Promise<string | undefined> {
        const loadedLabels = await loadLabels();
        // The tool unmounted while the list loaded, so no class picker may open.
        if (open.isClosed) return undefined;
        if (!loadedLabels) {
            toast.error(LABELS_LOAD_FAILED_MESSAGE);
            return undefined;
        }
        return (
            resolveStickyClass({
                collectionId,
                stickyClass: get(stickyClasses)[collectionId],
                classNames: loadedLabels.map((label) => label.annotation_label_name)
            }) ?? (await requestLabelName(collectionId, open))
        );
    }

    function loadLabels(): Promise<ReadAnnotationLabelsResponse | undefined> {
        if (labels.data) return Promise.resolve(labels.data);
        return labels.refetch().then((result) => result.data);
    }

    /** Asks the user for a class. Undefined when the user cancels or the stroke closed. */
    async function requestLabelName(
        collectionId: string,
        open: OpenStroke
    ): Promise<string | undefined> {
        const result = await requestLabel();
        // A closed stroke sends nothing, so its class must not become the sticky class.
        if (!result?.label || open.isClosed) return undefined;
        pickClass(collectionId, result.label);
        return result.label;
    }

    function currentMask(annotationId: string | null): PixelMask | null {
        if (annotationId === null) return null;
        return get(currentStore).currentMask(annotationId);
    }

    return { begin, commit, currentMask };
}

/** Mask tools live only inside the sample details panel, which provides the store. */
function requireMaskEditStore(): Readable<MaskEditStore> {
    const currentStore = useMaskEditStore();
    if (!currentStore) {
        throw new Error('useCommitMaskStroke needs a mask edit store: use it in the sample panel.');
    }
    return currentStore;
}
