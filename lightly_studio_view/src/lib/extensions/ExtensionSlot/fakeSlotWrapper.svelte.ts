import type { NavigationHrefs } from '$lib/extensions/slots';

// Controls FakeSlotWrapper from a test: whether it renders the fallback, and with which hrefs.
export const fakeSlotWrapper = $state<{ rendersFallback: boolean; hrefs?: NavigationHrefs }>({
    rendersFallback: true
});

export const resetFakeSlotWrapper = () => {
    fakeSlotWrapper.rendersFallback = true;
    fakeSlotWrapper.hrefs = undefined;
};
