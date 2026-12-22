export { default as ExtensionSlot } from './ExtensionSlot/ExtensionSlot.svelte';
export { default as NamedFiltersSlot } from './NamedFiltersSlot/NamedFiltersSlot.svelte';
export { default as SampleGridItemSlot } from './SampleGridItemSlot/SampleGridItemSlot.svelte';
export type { NavigationHrefs, SlotProps, SlotRegistry, WrapSlotComponentProps } from './slots';
// Turns the edit tools of the open sample off and on, for a component in a slot.
export { holdEditLock, type EditLock } from '#lib/hooks/index.ts';
// Shows the color of a class or annotation source, for a component in a slot.
export { ColorDot } from '#lib/components/SampleDetails/AnnotationCard/ColorDot/index.ts';
