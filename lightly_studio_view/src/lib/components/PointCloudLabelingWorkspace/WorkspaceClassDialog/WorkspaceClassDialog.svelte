<script lang="ts">
    import { untrack } from 'svelte';
    import { toast } from 'svelte-sonner';
    import { SelectClassDialog } from '#lib/components/index.ts';
    import { useWorkspaceControllerContext } from '../pointCloudWorkspaceLayoutContext.svelte';
    import { CuboidSourceSection } from './CuboidSourceSection';

    const controller = useWorkspaceControllerContext();
    const { editing, data, targetSource } = controller;
    const { showSelectClassDialog } = editing;
    type TrackSelection = Parameters<typeof editing.handleClassSelected>[1];
    const getCollectionId = () => controller.options.annotationSourceCollectionId;

    // The source chosen in the dialog. It is applied only on confirm.
    let draftSource = $state<{ name: string; isNew: boolean } | null>(null);
    let openedForCollectionId: string | undefined;

    $effect(() => {
        if (!$showSelectClassDialog) return;
        untrack(() => {
            openedForCollectionId = getCollectionId();
            const name = targetSource.targetSource;
            draftSource = name ? { name, isNew: name === targetSource.typedSource } : null;
        });
    });

    // Another tab can delete the drafted source while the dialog is open.
    const validDraftSource = $derived.by(() => {
        const names = data.annotationSourceNames ?? [];
        const isValid = draftSource && (draftSource.isNew || names.includes(draftSource.name));
        return isValid ? draftSource : null;
    });

    // A new cuboid in a track changes the interpolated cuboids of the track.
    const lockedTrackIds = $derived.by(() => {
        const source = data.annotationSources.find(({ name }) => name === validDraftSource?.name);
        if (!source) return [];
        return (editing.tracks.data ?? [])
            .filter(({ object_track_number }) =>
                controller.locks.isTrackLocked({
                    object_track_number,
                    annotation_source_id: source.id
                })
            )
            .map(({ object_track_id }) => object_track_id);
    });
    const unavailableTrackIds = $derived(new Set([...editing.occupiedTrackIds, ...lockedTrackIds]));

    /** The source can change after the track is chosen, to a source that has the track locked. */
    function dropLockedTrack(track?: TrackSelection): TrackSelection {
        if (!track?.objectTrackId || !lockedTrackIds.includes(track.objectTrackId)) return track;
        toast.info('The chosen track is locked, so the cuboid has no track.');
        return { objectTrackId: null, isNewTrack: false };
    }

    function confirm(label: string, track?: TrackSelection) {
        if (getCollectionId() !== openedForCollectionId) {
            editing.handleClassDialogCancel();
            return;
        }
        const unlockedTrack = dropLockedTrack(track);
        if (validDraftSource) {
            targetSource.setTarget(validDraftSource.name, { isNew: validDraftSource.isNew });
        }
        editing.handleClassSelected(label, unlockedTrack);
    }
</script>

<SelectClassDialog
    bind:open={$showSelectClassDialog}
    labels={editing.labels.data
        ?.map((label) => label.annotation_label_name ?? '')
        .filter(Boolean) ?? []}
    onConfirm={confirm}
    onCancel={editing.handleClassDialogCancel}
    canConfirm={validDraftSource !== null}
    initialLabel={$showSelectClassDialog ? editing.getRememberedLabel() : undefined}
    showTrackSelect
    tracks={editing.tracks.data ?? []}
    occupiedTrackIds={unavailableTrackIds}
>
    {#snippet extra()}
        <CuboidSourceSection
            sourceNames={data.annotationSourceNames ?? []}
            selected={validDraftSource}
            onSelect={(choice) => (draftSource = choice)}
        />
    {/snippet}
</SelectClassDialog>
