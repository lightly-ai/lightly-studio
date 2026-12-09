import type { Component, Snippet } from 'svelte';

export interface NavigationHrefs {
    previousHref: string | null;
    nextHref: string | null;
}

// Every slot and the props it passes to registered components. Slot names describe a place in
// the screen, never a feature. The comment above each slot is its layout contract: where it is
// and what fits there. The props can change while the component stays mounted.
export interface SlotProps {
    // The sample.details slots are in the image screen and in the MCAP sequence screen.

    // Wrap. Header row, left side. The component replaces the breadcrumb. Keep it to one line
    // that is not taller than the default breadcrumb.
    'sample.details.breadcrumb': { sampleId: string };
    // Wrap. Previous and next: buttons, arrow keys and timeline buttons. The component does not
    // draw. It renders the fallback with the hrefs of the previous and the next sample. A null
    // href hides or disables that direction. Without hrefs, the screen uses its own order. On
    // the MCAP screen the fallback is the full workspace: always render it, and put nothing
    // around it.
    'sample.details.navigation': { sampleId: string };
    // Add. Top of the details side panel, above the tags. Each component is a block of the panel
    // width and scrolls with the panel.
    'sample.details.side-panel': { sampleId: string };
}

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
