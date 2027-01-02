import type { Component, Snippet } from 'svelte';
import type { exportCollectionSceneUpdateOptions } from '#lib/api/lightly_studio_local/index.ts';
import type { TickView } from '#lib/api/lightly_studio_local/types.gen.ts';

export interface NavigationHrefs {
    previousHref: string | null;
    nextHref: string | null;
}

// The scope of an export, as the SceneUpdate export tab receives it.
export type SceneUpdateScope = Parameters<typeof exportCollectionSceneUpdateOptions>[0]['body'];

// The props of the slots that show one MCAP sequence.
export interface SequenceWorkspaceProps {
    datasetId: string;
    sequenceId: string;
    ticks: TickView[];
    /** Seq number of the active tick. */
    currentTick: number;
    /** Whether "Edit annotations" is on. */
    isEditing: boolean;
    /** Moves the workspace to the tick with this seq number. */
    onSelectTick: (seqNumber: number) => void;
}

// Every slot and the props it passes to registered components. Slot names describe a place in
// the screen, never a feature. The comment above each slot is its layout contract: where it is
// and what fits there. The props can change while the component stays mounted.
export interface SlotProps {
    // Add. Each card of the image grid and of the MCAP sequence grid. Top left corner, left of the
    // selection box. Keep it to one line. width is the card width in pixels: draw less on a small
    // card. The card keeps all clicks, drags and keyboard focus, so a control or a tooltip does not
    // work here. pageSampleIds are the samples of the same loaded page: the same ids in the same
    // order for each card of the page, also after more pages load. Use them as the query key and
    // set a staleTime, so that a page costs one request.
    'sample.grid.item': { sampleId: string; pageSampleIds: string[]; width: number };
    // Add. Filter panel of the image grid and of the MCAP sequence grid, below the tags. Each
    // component is a block of the panel width and scrolls with the panel. namedFilters has the
    // chosen values by filter name. The screen keeps the values, sends them with the grid filter
    // and clears them with the other filters, so the component only draws them. setNamedFilter
    // replaces the values of one filter, and an empty list removes the filter. Call it on a user
    // action: a call before the grid is mounted has no effect. Register each name on the server,
    // or the grid requests fail.
    'grid.filter-panel': {
        collectionId: string;
        namedFilters: Record<string, string[]>;
        setNamedFilter: (name: string, values: string[]) => void;
    };

    // The sample.details slots are in the image screen and in the MCAP sequence screen. The video
    // frame screen has only sample.details.side-panel.

    // Wrap. Header row, left side. The component replaces the breadcrumb. Keep it to one line
    // that is not taller than the default breadcrumb.
    'sample.details.breadcrumb': { sampleId: string };
    // Wrap. Previous and next: the arrows and arrow keys of the image screen, the timeline
    // buttons of the MCAP screen. The component does not draw. It renders the fallback with the
    // hrefs of the previous and the next sample. Build the hrefs with toSampleHref, which gives
    // the href of a sample in this screen. A null href hides or disables that direction. Without
    // hrefs, the screen uses its own order. On the MCAP screen the fallback is the full
    // workspace: always render it, and put nothing around it. Render it in exactly one place,
    // and show loading or the own order through its argument: a second render site mounts the
    // workspace again and loses unsaved work.
    'sample.details.navigation': { sampleId: string; toSampleHref: (sampleId: string) => string };
    // Add. Full width, between the header row and the sample. Each component is a block of one or
    // two lines, or renders nothing. It mounts again for each sample, so it never sees a second
    // sampleId, and unmounting removes its lock. It can hold the edit lock (holdEditLock): until
    // it knows the answer for its sample it holds `pending`, never `open`. When several
    // components hold it, the most restrictive lock applies.
    'sample.details.notice': { sampleId: string };
    // Add. Top of the details side panel, above the tags. Each component is a block of the panel
    // width and scrolls with the panel.
    'sample.details.side-panel': { sampleId: string };
    // Add. Header row, right side, before the screen's own buttons. One line: buttons of size
    // sm (h-8). toSampleHref gives the href of a sample in this screen.
    'sample.details.header-actions': {
        sampleId: string;
        toSampleHref: (sampleId: string) => string;
    };
    // Wrap. The root collection item in the header, one line high. title is its default label.
    // A title argument to the fallback replaces the label.
    'nav.collection': { collectionId: string; title: string };

    // The sequence slots are in the MCAP workspace only.

    // Add. In the rows area of the timeline, as the first panel above "Frame tag tracks". It is
    // inside the timeline viewport, so a component can read the viewport context with the
    // exported TimelineTickGrid and TimelineLane. Each component is a full-width panel that
    // scrolls with the rows. It counts for the rows resizer and the sticky header offsets, like
    // the other panels. A registered component makes the rows area show, also when the other
    // panels are hidden. A component that is hidden renders nothing. Without a component, the
    // rows look as before.
    'sequence.timeline.panel': SequenceWorkspaceProps;
    // Add. In the side panel, between "Frame tags" and "Annotations". Shown only while the
    // workspace shows a sequence. Each component is one Segment of the panel width and scrolls
    // with the panel.
    'sequence.side-panel.section': SequenceWorkspaceProps;
    // Add. In the workspace header, after the layout toggles and before the divider. Each
    // component is one toggle button of the size of the layout toggles. Render it with the
    // exported WorkspaceLayoutToggles.
    'sequence.header.toggle': { sequenceId: string };
    // Add. In the SceneUpdate export tab, below the fields of the tab. setRequestQuery sets a
    // query for this component only. Pass undefined to clear it. Prepare and write merge the
    // queries in registration order. For duplicate keys the last component wins.
    'export.scene-update.options': {
        collectionId: string;
        scope: SceneUpdateScope;
        setRequestQuery: (query: Record<string, string> | undefined) => void;
    };
}

// Use an add slot to put content next to the OSS content. Use a wrap slot only when another build
// must replace or steer the OSS content: the OSS content becomes the fallback.
// The wrap slots and the parameters of their fallback. A slot that is not here is an add slot.
export interface FallbackParams {
    'sample.details.breadcrumb': [];
    'sample.details.navigation': [hrefs?: NavigationHrefs];
    'nav.collection': [title?: string];
}

export type WrapSlotName = keyof FallbackParams;
export type AddSlotName = Exclude<keyof SlotProps, WrapSlotName>;

// The props of a component in a wrap slot. The component decides if it renders the fallback.
export type WrapSlotComponentProps<Name extends WrapSlotName> = SlotProps[Name] & {
    fallback: Snippet<FallbackParams[Name]>;
};

// An add slot renders all its components in order. A wrap slot takes at most one component.
export type SlotRegistry = {
    [Name in AddSlotName]?: Component<SlotProps[Name]>[];
} & {
    [Name in WrapSlotName]?: Component<WrapSlotComponentProps<Name>>;
};
