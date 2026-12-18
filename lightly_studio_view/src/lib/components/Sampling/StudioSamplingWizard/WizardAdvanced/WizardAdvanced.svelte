<script lang="ts">
    import { refreshSimilarityIds } from './combination';
    import { untrack } from 'svelte';
    import * as Dialog from '#lib/components/ui/dialog/index.ts';
    import { Button } from '#lib/components/ui/button/index.ts';
    import { usePostHog } from '#lib/hooks/index.ts';
    import {
        useStrategyBuilder,
        type StrategyInstance
    } from '#lib/hooks/useStrategyBuilder/index.ts';
    import StrategyEditor from '../../StrategyEditor/StrategyEditor.svelte';
    import type { SamplingTagList } from '../useSamplingRequest.svelte';

    interface Props {
        sampleType: 'image' | 'video';
        collectionId: string;
        initial: StrategyInstance[];
        tagList: SamplingTagList;
        draftProblem: (draft: StrategyInstance[]) => string | undefined;
        onapply: (instances: StrategyInstance[]) => void;
        onclose: () => void;
    }
    const { sampleType, collectionId, initial, tagList, draftProblem, onapply, onclose }: Props =
        $props();
    const { error, loadTags } = $derived(tagList);
    const { trackEvent } = usePostHog();
    const builder = useStrategyBuilder();
    const { instances } = builder;
    const original = untrack(() => $state.snapshot(initial));
    instances.set(structuredClone(original));

    const problem = $derived(draftProblem($instances));

    function settings(strategies: StrategyInstance[]) {
        return JSON.stringify(strategies.map(({ type, params }) => ({ type, params })));
    }
    function apply() {
        if (settings($instances) !== settings(original)) {
            onapply(refreshSimilarityIds($instances, original));
            trackEvent('sampling_combination_applied', {
                collection_id: collectionId,
                strategy_count: $instances.length
            });
        }
        onclose();
    }
</script>

<Dialog.Root
    open
    onOpenChange={(open) => {
        if (!open) onclose();
    }}
>
    <Dialog.Content class="flex max-h-[85dvh] flex-col bg-card sm:max-w-[560px]">
        <Dialog.Header>
            <Dialog.Title>Advanced sampling</Dialog.Title>
            <Dialog.Description>
                Combine strategies and adjust their strengths for the current view.
            </Dialog.Description>
        </Dialog.Header>
        <div class="grid min-h-0 gap-4 overflow-y-auto p-1">
            {#if $error}
                <p role="alert">Could not load example tags.</p>
                <Button variant="outline" onclick={loadTags}>Retry</Button>
            {/if}
            <StrategyEditor
                {collectionId}
                {builder}
                {tagList}
                isVideoCollection={sampleType === 'video'}
                isSequenceCollection={false}
            />
        </div>
        {#if problem}<p role="status" class="text-sm text-muted-foreground">{problem}</p>{/if}
        <Dialog.Footer>
            <Button variant="outline" onclick={onclose}>Cancel</Button>
            <Button disabled={!!problem} onclick={apply}>Apply</Button>
        </Dialog.Footer>
    </Dialog.Content>
</Dialog.Root>
