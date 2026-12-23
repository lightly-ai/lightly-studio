<script lang="ts">
    import { untrack, type ComponentProps } from 'svelte';
    import { SelectList } from '#lib/components/SelectList/index.ts';
    import type { TrackWithClassNameView } from '#lib/api/lightly_studio_local/index.ts';

    type ListItem = ComponentProps<typeof SelectList>['items'][number];

    const NO_TRACK_VALUE = '__no_track__';
    const NEW_TRACK_VALUE = '__new_track__';

    interface Props {
        tracks: TrackWithClassNameView[];
        value?: string;
        /** Label shown for the empty option. Defaults to "No track". */
        noSelectionLabel?: string;
        /** When false, hides the "+ New track" option. Defaults to true. */
        showNewTrack?: boolean;
        /** When true, the selector is greyed out and non-interactive. */
        disabled?: boolean;
        /** When true, shows a loading spinner next to the selector. */
        isLoading?: boolean;
        /** Additional CSS class for the inner SelectList. */
        className?: string;
        onValueChange?: (value: string | null, isNewTrack: boolean) => void;
    }

    let {
        tracks,
        value = $bindable(NO_TRACK_VALUE),
        noSelectionLabel = 'No track',
        showNewTrack = true,
        disabled = false,
        isLoading = false,
        className = 'min-w-0',
        onValueChange
    }: Props = $props();

    const NEW_TRACK_LABEL = '+ New track';

    function trackLabel(t: TrackWithClassNameView): string {
        return t.annotation_class_name
            ? `${t.annotation_class_name} - ${t.object_track_number}`
            : `Track ${t.object_track_number}`;
    }

    const noTrackItem = $derived<ListItem>({
        value: noSelectionLabel,
        label: noSelectionLabel
    });
    const newTrackItem: ListItem = { value: NEW_TRACK_LABEL, label: NEW_TRACK_LABEL };

    const sortedItems = $derived.by(() => {
        return [...tracks]
            .sort((a, b) => {
                const classA = a.annotation_class_name ?? '';
                const classB = b.annotation_class_name ?? '';
                const cmp = classA.localeCompare(classB);
                if (cmp !== 0) return cmp;
                return a.object_track_number - b.object_track_number;
            })
            .map((t): ListItem => {
                const label = trackLabel(t);
                return { value: label, label };
            });
    });

    let selectedItem = $state<ListItem | undefined>(undefined);

    $effect(() => {
        let label: string;
        if (value === NO_TRACK_VALUE) {
            label = noSelectionLabel;
        } else if (value === NEW_TRACK_VALUE) {
            label = NEW_TRACK_LABEL;
        } else {
            const track = tracks.find((t) => t.object_track_id === value);
            label = track ? trackLabel(track) : noSelectionLabel;
        }
        if (untrack(() => selectedItem?.value) !== label) {
            selectedItem = { value: label, label };
        }
    });

    function handleSelect(item: ListItem) {
        if (item.value === noSelectionLabel) {
            value = NO_TRACK_VALUE;
            onValueChange?.(null, false);
        } else if (item.value === NEW_TRACK_LABEL) {
            value = NEW_TRACK_VALUE;
            onValueChange?.(null, true);
        } else {
            const track = tracks.find((t) => trackLabel(t) === item.value);
            if (track) {
                value = track.object_track_id;
                onValueChange?.(track.object_track_id, false);
            }
        }
    }
</script>

<div data-testid="track-select">
    <SelectList
        bind:selectedItem
        items={sortedItems}
        pinnedTop={[noTrackItem]}
        pinnedBottom={showNewTrack ? [newTrackItem] : []}
        label={noSelectionLabel}
        placeholder="Search track..."
        {className}
        allowCreate={false}
        {disabled}
        {isLoading}
        onSelect={handleSelect}
    />
</div>
