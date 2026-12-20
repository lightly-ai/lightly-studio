import type { Component, Snippet } from 'svelte';
import type { exportCollectionSceneUpdateOptions } from '$lib/api/lightly_studio_local';
import type { TickView } from '$lib/api/lightly_studio_local/types.gen';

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
    // The sample.details slots are in the image screen and in the MCAP sequence screen.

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
    // Add. Top of the details side panel, above the tags. Each component is a block of the panel
    // width and scrolls with the panel.
    'sample.details.side-panel': { sampleId: string };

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
