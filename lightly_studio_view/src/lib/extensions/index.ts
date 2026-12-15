export { default as ExtensionSlot } from './ExtensionSlot/ExtensionSlot.svelte';
export type { NavigationHrefs, SlotProps, SlotRegistry, WrapSlotComponentProps } from './slots';
export {
    subscribeUiActivity,
    type UiActivityEvent,
    type UiActivityFilter,
    type UiActivityKind,
    type UiViewName
} from '$lib/utils/uiActivity/uiActivity';
