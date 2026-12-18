<script lang="ts">
    import SlidersHorizontal from '@lucide/svelte/icons/sliders-horizontal';
    import type { ComponentProps } from 'svelte';
    import { usePostHog } from '#lib/hooks/index.ts';
    import { Button } from '#lib/components/ui/button/index.ts';
    import WizardAdvanced from './WizardAdvanced.svelte';

    interface Props extends Omit<ComponentProps<typeof WizardAdvanced>, 'onclose'> {
        disabled: boolean;
        available?: number;
    }

    const {
        sampleType,
        collectionId,
        initial,
        draftProblem,
        tagList,
        disabled,
        available,
        onapply
    }: Props = $props();
    const { trackEvent } = usePostHog();
    const { tags } = $derived(tagList);
    let editing = $state(false);
    function openAdvanced() {
        editing = true;
        if (!$tags.length) void tagList.loadTags();
        trackEvent('sampling_dialog_opened', {
            collection_id: collectionId,
            filtered_sample_count: available,
            trigger: 'sampling_panel'
        });
    }
</script>

<Button variant="ghost" size="xs" {disabled} onclick={openAdvanced}>
    <SlidersHorizontal aria-hidden="true" />Advanced
</Button>
{#if editing}
    <WizardAdvanced
        {sampleType}
        {collectionId}
        {initial}
        {tagList}
        {draftProblem}
        {onapply}
        onclose={() => (editing = false)}
    />
{/if}
