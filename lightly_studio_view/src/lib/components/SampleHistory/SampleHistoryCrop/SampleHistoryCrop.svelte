<script lang="ts">
    import { useSampleHistoryContext } from '$lib/contexts/SampleHistory.svelte';
    import { getColorByLabel } from '$lib/utils';
    import type { HistoryShape } from '../sampleHistoryRows';
    import SampleHistoryShape from '../SampleHistoryShape/SampleHistoryShape.svelte';
    import { cropViewBox } from './cropViewBox';

    const FALLBACK_COLOR = 'white';

    const {
        shapeDiff,
        labelName
    }: { shapeDiff: { before: HistoryShape; after: HistoryShape }; labelName: string | null } =
        $props();

    const image = $derived(useSampleHistoryContext()?.image ?? null);
    const stroke = $derived(labelName ? getColorByLabel(labelName, 1).color : FALLBACK_COLOR);
    const viewBox = $derived.by(() => {
        if (!image) return null;
        const crop = cropViewBox({ ...shapeDiff, image });
        return `${crop.x} ${crop.y} ${crop.width} ${crop.height}`;
    });
</script>

{#if image && viewBox}
    <div data-testid="sample-history-crop">
        <svg class="block h-auto w-full rounded-sm bg-black" {viewBox}>
            <image href={image.url} x="0" y="0" width={image.width} height={image.height} />
            <SampleHistoryShape shape={shapeDiff.before} {stroke} isDashed={true} />
            <SampleHistoryShape shape={shapeDiff.after} {stroke} isDashed={false} />
        </svg>
        <div class="mt-1.5 flex gap-3 text-muted-foreground">
            <span class="flex items-center gap-1.5">
                <span class="w-3.5 border-t-2 border-dashed" style:border-color={stroke}></span>
                before
            </span>
            <span class="flex items-center gap-1.5">
                <span class="w-3.5 border-t-2" style:border-color={stroke}></span>
                after
            </span>
        </div>
    </div>
{/if}
