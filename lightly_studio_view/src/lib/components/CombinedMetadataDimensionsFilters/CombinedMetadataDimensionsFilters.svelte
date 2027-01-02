<script lang="ts">
    import X from '@lucide/svelte/icons/x';
    import Segment from '#lib/components/Segment/Segment.svelte';
    import { FilterActionButton } from '#lib/components/FilterActionButton/index.ts';
    import { useCategoricalFieldCounts } from '#lib/components/CategoricalMetadataFilters/index.ts';
    import type { MetadataValueCountsFilter } from '#lib/hooks/index.ts';
    import type { CategoricalMetadataValue } from '#lib/services/types.ts';
    import { Input } from '#lib/components/ui/input/index.ts';
    import { setFieldSearchContext } from '#lib/components/MetadataFieldHeader/index.ts';
    import MetadataFieldRow from './MetadataFieldRow.svelte';
    import { MANY_FIELDS, matchesFieldSearch } from './metadataFieldList';
    import { isFieldActive, orderByActive } from './metadataFields';
    import { keepFocusOnMove } from './keepFocusOnMove.svelte';
    import { useHeldActiveFields } from './useHeldActiveFields.svelte';
    import { useMetadataFieldList } from './useMetadataFieldList.svelte';

    interface Props {
        /** Collection whose metadata fields are listed. */
        collectionId: string;
        /** Whether to show the width and height sliders. Views whose samples cannot be filtered by size hide them. */
        showDimensions?: boolean;
        /** Whether the collection contains videos; shows video field filters instead of dimension filters. */
        isVideos?: boolean;
        /** Whether the collection contains video frames; shows frame number filter. */
        isVideoFrames?: boolean;
        /** Called when any filter range changes, with the field name and new min/max values. */
        onFilterChanged?: (fieldName: string, min: number, max: number) => void;
        /** Filter for the categorical value counts. `undefined` counts all samples. */
        categoricalCountsFilter?: MetadataValueCountsFilter;
        categoricalKeys?: string[];
        onCategoricalValueToggle: (field: string, value: CategoricalMetadataValue) => void;
        onCategoricalValuesSet: (field: string, values: CategoricalMetadataValue[]) => void;
        onCategoricalValuesClear: (field: string) => void;
    }

    const {
        collectionId,
        showDimensions = true,
        isVideos = false,
        isVideoFrames = false,
        onFilterChanged,
        categoricalCountsFilter,
        categoricalKeys = [],
        onCategoricalValueToggle,
        onCategoricalValuesSet,
        onCategoricalValuesClear
    }: Props = $props();

    const list = useMetadataFieldList({
        getCollectionId: () => collectionId,
        getShowImageDimensions: () => showDimensions && !isVideos && !isVideoFrames,
        getIsVideos: () => isVideos,
        getIsVideoFrames: () => isVideoFrames,
        // The value counts cannot use a video frame filter, so frames list no categorical fields.
        getCategoricalKeys: () => (isVideoFrames ? [] : categoricalKeys),
        onRangeCommitted: (key, min, max) => onFilterChanged?.(key, min, max)
    });

    let fieldSearch = $state('');
    setFieldSearchContext(() => fieldSearch);
    let rowsElement = $state<HTMLElement>();
    let rowsMinHeight = $state<number>();
    // While searching, the rows keep their height so the search box does not move.
    const setFieldSearch = (value: string) => {
        if (!fieldSearch && value) rowsMinHeight = rowsElement?.offsetHeight;
        if (!value) rowsMinHeight = undefined;
        fieldSearch = value;
    };
    // Fields start collapsed, so the section stays short.
    let expandedFields = $state<Record<string, boolean>>({});
    const fieldCount = $derived(list.fields.length);
    const isExpanded = (id: string) => expandedFields[id] ?? false;
    const toggleExpanded = (id: string) => {
        expandedFields = { ...expandedFields, [id]: !isExpanded(id) };
    };

    const held = useHeldActiveFields(() => list.fields.filter(isFieldActive).map(({ id }) => id));
    const ordered = $derived(
        orderByActive(
            list.fields.filter((field) => matchesFieldSearch(field.title, fieldSearch)),
            (field) => held.isActive(field.id, isFieldActive(field))
        )
    );
    let listElement = $state<HTMLElement>();
    keepFocusOnMove(
        () => listElement,
        () => ordered.fields.map((field) => field.id),
        // Chrome focuses a clicked control. When the pointer leaves, keeping that row on screen
        // would scroll the panel under the pointer.
        () => !held.isReleasingByPointer
    );
    const hasActiveField = $derived(list.fields.some(isFieldActive));

    // Expanded fields show their values and active fields their "N of M" summary, so only
    // those categorical fields are requested.
    const counts = useCategoricalFieldCounts(() => ({
        collectionId,
        filter: categoricalCountsFilter,
        fields: ordered.fields
            .filter(
                (field) =>
                    field.kind === 'categorical' && (isExpanded(field.id) || isFieldActive(field))
            )
            .map((field) => field.key)
    }));
</script>

<!-- All metadata filters share one section: active fields first, then a line, then the other
     fields. The order holds while the user works in the rows. Ranges use a slider, categorical
     fields a value list. -->
<Segment title="Metadata">
    <div class="space-y-4" bind:this={listElement}>
        {#if fieldCount > MANY_FIELDS}
            <Input
                value={fieldSearch}
                oninput={(event) => setFieldSearch(event.currentTarget.value)}
                placeholder="Search metadata fields…"
                aria-label="Search metadata fields"
                class="h-8"
            />
        {/if}
        <div class="flex">
            <FilterActionButton
                label="Clear"
                icon={X}
                onclick={list.resetAll}
                disabled={!hasActiveField}
            />
        </div>

        <!-- The handlers only watch where the user works. The controls in the rows are interactive. -->
        <!-- svelte-ignore a11y_no_static_element_interactions -->
        <div
            class="space-y-4"
            bind:this={rowsElement}
            style:min-height={rowsMinHeight ? `${rowsMinHeight}px` : undefined}
            data-testid="metadata-field-rows"
            onpointerenter={held.onpointerenter}
            onpointerleave={held.onpointerleave}
            onkeydowncapture={held.onkeydown}
            onfocusout={held.onfocusout}
        >
            {#each ordered.fields as field, index (field.id)}
                {@const expanded = isExpanded(field.id)}
                {#if index === ordered.activeCount && ordered.activeCount > 0}
                    <hr data-testid="metadata-active-separator" class="border-border" />
                {/if}
                <div data-field-id={field.id}>
                    <MetadataFieldRow
                        {field}
                        {expanded}
                        onToggleExpanded={() => toggleExpanded(field.id)}
                        {counts}
                        onCommitRange={(range) => list.commitRange(field.id, range)}
                        onReset={() => list.reset(field.id)}
                        {onCategoricalValueToggle}
                        {onCategoricalValuesSet}
                        {onCategoricalValuesClear}
                    />
                </div>
            {/each}
        </div>
    </div>
</Segment>
