<script lang="ts">
    import { onMount } from 'svelte';
    import { cn } from '#lib/utils/index.ts';
    import type { ScreenPoint } from '#lib/components/PointCloudLabelingWorkspace/CuboidDraft/index.ts';
    import { getLastClientPointer } from './lastClientPointer';

    /** Circle of the spray brush that follows the pointer over its parent element. */
    interface Props {
        /** Brush radius in screen pixels. */
        radius: number;
        isErasing: boolean;
    }

    let { radius, isErasing }: Props = $props();
    let cursor: HTMLDivElement;
    let position = $state<ScreenPoint | null>(null);

    function place(clientX: number, clientY: number): void {
        // The cursor stays in the layout while invisible, so it keeps its offset parent.
        const origin = (cursor.offsetParent ?? cursor.parentElement)?.getBoundingClientRect();
        if (!origin) return;
        const x = clientX - origin.left;
        const y = clientY - origin.top;
        const isInside = x >= 0 && y >= 0 && x <= origin.width && y <= origin.height;
        position = isInside ? { x, y } : null;
    }

    function followPointer(event: PointerEvent): void {
        place(event.clientX, event.clientY);
    }

    function hide(): void {
        position = null;
    }

    onMount(() => {
        const container = cursor.parentElement;
        const lastPointer = getLastClientPointer();
        if (lastPointer) place(lastPointer.x, lastPointer.y);
        container?.addEventListener('pointermove', followPointer);
        container?.addEventListener('pointerleave', hide);
        return () => {
            container?.removeEventListener('pointermove', followPointer);
            container?.removeEventListener('pointerleave', hide);
        };
    });
</script>

<div
    bind:this={cursor}
    class={cn(
        'pointer-events-none absolute rounded-full border border-white',
        isErasing && 'border-dashed border-red-500',
        !position && 'invisible'
    )}
    style:left="{(position?.x ?? 0) - radius}px"
    style:top="{(position?.y ?? 0) - radius}px"
    style:width="{2 * radius}px"
    style:height="{2 * radius}px"
></div>
