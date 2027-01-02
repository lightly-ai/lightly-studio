import {
    AnnotationClassNotAvailableError,
    getCreateLabelErrorMessage,
    useAnnotationLabels,
    useCreateAnnotation,
    useCreateLabel,
    useGlobalStorage,
    useSelectClassDialog,
    useTracks
} from '#lib/hooks/index.ts';
import { get } from 'svelte/store';
import { toast } from 'svelte-sonner';
import type { AnnotationCreateInput } from '#lib/api/lightly_studio_local/index.ts';
import type { CuboidBox } from '#lib/components/PointCloudLabelingWorkspace/CuboidDraft/index.ts';
import { CUBOID_SOURCE_MESSAGES, type CuboidTarget } from '../useCuboidTargetSource';
import type { WorkspaceTool } from '../domain';

interface SceneFrame {
    frameId: string;
}

interface Params {
    /** The annotation source new cuboids go to. */
    getTarget: () => CuboidTarget;
    getCollectionId: () => string | undefined;
    getDatasetId: () => string;
    getTickSampleId: () => string | undefined;
    getSceneFrame: () => SceneFrame | null;
    /** Whether the user locked the track in the source against edits. */
    isTrackLocked: (trackNumber: number, sourceName: string) => boolean;
}

type TrackSelection = NonNullable<
    Parameters<ReturnType<typeof useSelectClassDialog>['handleConfirm']>[1]
>;

interface CreateCuboidParams {
    frame: SceneFrame | null;
    box: CuboidBox;
    labelId: string;
    sampleId: string;
    sourceName: string;
    track?: TrackSelection;
}

interface UseCreateCuboidAnnotationReturn {
    handleCreateCuboid: (
        box: CuboidBox,
        onCreated: (annotationId: string) => void | Promise<void>,
        selectClass?: boolean,
        tool?: WorkspaceTool
    ) => Promise<void>;
    showSelectClassDialog: ReturnType<typeof useSelectClassDialog>['open'];
    handleClassSelected: ReturnType<typeof useSelectClassDialog>['handleConfirm'];
    handleClassDialogCancel: ReturnType<typeof useSelectClassDialog>['handleCancel'];
    /** The class remembered for the collection, preselected in the class dialog. */
    getRememberedLabel: () => string | undefined;
    labels: ReturnType<typeof useAnnotationLabels>;
    tracks: ReturnType<typeof useTracks>;
}

function buildCuboidInput({
    frame,
    box,
    labelId,
    sampleId,
    sourceName,
    track
}: CreateCuboidParams): AnnotationCreateInput {
    return {
        parent_sample_id: sampleId,
        annotation_type: 'cuboid_3d',
        annotation_label_id: labelId,
        annotation_collection_name: sourceName,
        object_track_id: track?.objectTrackId ?? undefined,
        create_new_track: track?.isNewTrack ?? false,
        cuboid_3d: {
            frame_id: frame?.frameId ?? '',
            px: box.center[0],
            py: box.center[1],
            pz: box.center[2],
            // The heading is a rotation around the vertical axis.
            qx: 0,
            qy: 0,
            qz: Math.sin(box.yaw / 2),
            qw: Math.cos(box.yaw / 2),
            sx: box.size[0],
            sy: box.size[1],
            sz: box.size[2]
        }
    };
}

/** Creates point-cloud cuboids using the last selected annotation class when available. */
export function useCreateCuboidAnnotation({
    getTarget,
    getCollectionId,
    getDatasetId,
    getTickSampleId,
    getSceneFrame,
    isTrackLocked
}: Params): UseCreateCuboidAnnotationReturn {
    const {
        open: showSelectClassDialog,
        requestLabel,
        handleConfirm: handleClassSelected,
        handleCancel: handleClassDialogCancel
    } = useSelectClassDialog();
    const { createLabel } = useCreateLabel({ getCollectionId: () => getCollectionId() ?? '' });
    const { createAnnotation } = useCreateAnnotation({
        getCollectionId: () => getCollectionId() ?? ''
    });
    const labels = useAnnotationLabels(() => ({ collectionId: getCollectionId() ?? '' }));
    const tracks = useTracks(() => getDatasetId());
    const { lastAnnotationLabel, updateLastAnnotationLabel, isEditingMode } = useGlobalStorage();

    async function selectAnnotationLabel(
        collectionId: string,
        selectClass: boolean
    ): Promise<{ label: string; track?: TrackSelection } | null> {
        const stored = get(lastAnnotationLabel)[collectionId] ?? null;
        if (stored && !selectClass) return { label: stored };
        const selection = await requestLabel();
        if (!selection?.label) return null;
        updateLastAnnotationLabel(collectionId, selection.label);
        return { label: selection.label, track: selection.track };
    }

    function forgetLastAnnotationLabel(collectionId: string) {
        lastAnnotationLabel.update((value) => {
            delete value[collectionId];
            return value;
        });
    }

    /** Returns the classes of the collection, or null when they cannot load. */
    async function loadLabels(): Promise<NonNullable<typeof labels.data> | null> {
        if (labels.data !== undefined) return labels.data;
        const result = await labels.refetch();
        return result.isError || result.data === undefined ? null : result.data;
    }

    async function findOrCreateLabelId(
        collectionId: string,
        labelName: string,
        hasEditingEnded: () => boolean
    ): Promise<string | null> {
        const currentData = await loadLabels();
        if (currentData === null) return null;
        const existingLabel = currentData.find(
            (label) => label.annotation_label_name === labelName
        );
        if (existingLabel?.annotation_label_id) return existingLabel.annotation_label_id;
        // The edit lock can close while the labels load. A new class is an edit too.
        if (hasEditingEnded()) return null;
        try {
            const label = await createLabel({
                dataset_id: getDatasetId(),
                annotation_label_name: labelName
            });
            await labels.refetch();
            return label.annotation_label_id ?? null;
        } catch (error) {
            // Forget a rejected class, so the next attempt asks for a class again.
            if (error instanceof AnnotationClassNotAvailableError) {
                forgetLastAnnotationLabel(collectionId);
            }
            toast.error(
                getCreateLabelErrorMessage(
                    error,
                    'Failed to create annotation class. Please try again.'
                )
            );
            return null;
        }
    }

    async function saveCuboid(params: CreateCuboidParams, tool: WorkspaceTool): Promise<string> {
        const annotation = await createAnnotation(buildCuboidInput(params), { tool });
        toast.success(`Cuboid added to ${params.sourceName}`);
        return annotation.sample_id;
    }

    /** Returns the source for a new cuboid, or null after telling the user why there is none. */
    function getTargetSourceOrExplain(): string | null {
        const { targetSource, blockedReason, needsPick } = getTarget();
        if (blockedReason) toast.error(blockedReason);
        else if (needsPick) toast.error(CUBOID_SOURCE_MESSAGES.pick);
        return targetSource;
    }

    /** Returns the chosen track, or undefined after telling the user that the source has it locked. */
    function getUnlockedTrackOrExplain(
        track: TrackSelection | undefined,
        sourceName: string
    ): TrackSelection | undefined {
        const chosenTrack = tracks.data?.find(
            ({ object_track_id }) => object_track_id === track?.objectTrackId
        );
        if (!chosenTrack || !isTrackLocked(chosenTrack.object_track_number, sourceName)) {
            return track;
        }
        toast.info('The chosen track is locked, so the cuboid has no track.');
        return undefined;
    }

    function getRememberedLabel(): string | undefined {
        const collectionId = getCollectionId();
        return collectionId ? get(lastAnnotationLabel)[collectionId] : undefined;
    }

    function isBlocked(): boolean {
        const { blockedReason } = getTarget();
        if (blockedReason) toast.error(blockedReason);
        return blockedReason !== null;
    }

    /**
     * Watches edit mode from now on. Editing that ends and starts again still counts as ended, so
     * a cuboid of the earlier edit session is not saved in the new one.
     */
    function watchEditingEnd(): { hasEnded: () => boolean; stop: () => void } {
        let hasEnded = false;
        let isInitialValue = true;
        const stop = isEditingMode.subscribe((isEditing) => {
            if (!isInitialValue && !isEditing) hasEnded = true;
            isInitialValue = false;
        });
        return { hasEnded: () => hasEnded, stop };
    }

    /**
     * Asks for the class and the track when needed and returns the class ID and the track, or
     * null when the cuboid is cancelled.
     */
    async function selectLabelAndTrack(
        collectionId: string,
        sampleId: string,
        selectClass: boolean,
        hasEditingEnded: () => boolean
    ): Promise<{ labelId: string; track?: TrackSelection } | null> {
        // The dialog also asks for the source when none is picked.
        const askInDialog = selectClass || getTarget().needsPick;
        const selection = await selectAnnotationLabel(collectionId, askInDialog);
        // Cancel if the active tick changed or editing ended, for example by the edit lock, while
        // the class dialog was open.
        if (!selection || getTickSampleId() !== sampleId || hasEditingEnded()) return null;
        const labelId = await findOrCreateLabelId(collectionId, selection.label, hasEditingEnded);
        // Cancel if the active sample or collection changed or editing ended while finding or
        // creating the label.
        const isSameScene = getTickSampleId() === sampleId && getCollectionId() === collectionId;
        return labelId && isSameScene && !hasEditingEnded()
            ? { labelId, track: selection.track }
            : null;
    }

    async function trySaveCuboid(
        params: CreateCuboidParams,
        tool: WorkspaceTool
    ): Promise<string | null> {
        try {
            return await saveCuboid(params, tool);
        } catch {
            toast.error('Failed to create annotation. Please try again.');
            return null;
        }
    }

    async function notifyCreated(
        onCreated: (annotationId: string) => void | Promise<void>,
        annotationId: string
    ): Promise<void> {
        try {
            await Promise.all([onCreated(annotationId), tracks.refetch()]);
        } catch {
            toast.error(
                'Annotation created, but the workspace could not refresh. Please try again.'
            );
        }
    }

    async function handleCreateCuboid(
        box: CuboidBox,
        onCreated: (annotationId: string) => void | Promise<void>,
        selectClass = false,
        tool: WorkspaceTool = 'create-cuboid'
    ): Promise<void> {
        const collectionId = getCollectionId();
        const sampleId = getTickSampleId();
        const frame = getSceneFrame();
        if (!collectionId || !sampleId || isBlocked()) return;
        const editingEnd = watchEditingEnd();
        let selection: Awaited<ReturnType<typeof selectLabelAndTrack>>;
        try {
            selection = await selectLabelAndTrack(
                collectionId,
                sampleId,
                selectClass,
                editingEnd.hasEnded
            );
        } finally {
            editingEnd.stop();
        }
        if (!selection) return;
        // The user can change the source while the class dialog is open.
        const sourceName = getTargetSourceOrExplain();
        if (!sourceName) return;
        const { labelId } = selection;
        // The source or the lock can change after the track is chosen.
        const track = getUnlockedTrackOrExplain(selection.track, sourceName);
        const annotationId = await trySaveCuboid(
            { frame, box, labelId, sampleId, sourceName, track },
            tool
        );
        if (annotationId) await notifyCreated(onCreated, annotationId);
    }

    return {
        handleCreateCuboid,
        getRememberedLabel,
        showSelectClassDialog,
        handleClassSelected,
        handleClassDialogCancel,
        labels,
        tracks
    };
}
