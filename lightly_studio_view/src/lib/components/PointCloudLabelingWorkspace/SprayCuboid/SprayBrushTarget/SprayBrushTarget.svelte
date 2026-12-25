<script lang="ts">
    import { CuboidDraftPreview } from '#lib/components/PointCloudLabelingWorkspace/CuboidDraft/index.ts';
    import SprayHighlightPoints from '../SprayHighlightPoints/SprayHighlightPoints.svelte';
    import { useSprayBrush } from '../useSprayBrush';
    import type { SprayCuboid } from '../useSprayCuboid';

    /** Spray brush input of one viewport, with the sprayed points and the fitted box. */
    interface Props {
        /** Spray state shared by all viewports. */
        spray: SprayCuboid;
    }

    let { spray }: Props = $props();
    useSprayBrush({ getSpray: () => spray });
</script>

<SprayHighlightPoints selection={spray.selection} />
{#if spray.selection.previewBox}
    <CuboidDraftPreview box={spray.selection.previewBox} />
{/if}
