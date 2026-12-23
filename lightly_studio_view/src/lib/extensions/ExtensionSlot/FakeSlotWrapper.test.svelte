<script lang="ts" module>
    import { writable } from 'svelte/store';
    import type { NavigationHrefs } from '#lib/extensions/index.ts';

    interface FakeSlotWrapperState {
        rendersFallback: boolean;
        hrefs?: NavigationHrefs;
    }

    const initialState: FakeSlotWrapperState = { rendersFallback: true };

    // Lets a test choose whether the fake renders the fallback, and with which hrefs.
    const fakeSlotWrapper = writable<FakeSlotWrapperState>(initialState);

    export const setFakeSlotWrapper = (change: Partial<FakeSlotWrapperState>) =>
        fakeSlotWrapper.update((state) => ({ ...state, ...change }));

    export const resetFakeSlotWrapper = () => fakeSlotWrapper.set(initialState);
</script>

<script lang="ts">
    import type { Snippet } from 'svelte';

    // toSampleHref is optional, so the same fake also fits the breadcrumb slot.
    interface Props {
        sampleId: string;
        toSampleHref?: (sampleId: string) => string;
        fallback: Snippet<[hrefs?: NavigationHrefs]>;
    }

    const { sampleId, toSampleHref, fallback }: Props = $props();
</script>

<span data-testid="fake-slot-wrapper" data-target-href={toSampleHref?.('target-sample')}>
    {sampleId}
</span>
{#if $fakeSlotWrapper.rendersFallback}
    {@render fallback($fakeSlotWrapper.hrefs)}
{/if}
