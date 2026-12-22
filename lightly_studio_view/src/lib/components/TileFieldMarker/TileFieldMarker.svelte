<script lang="ts">
    import FileText from '@lucide/svelte/icons/file-text';
    import Layers from '@lucide/svelte/icons/layers';
    import Tag from '@lucide/svelte/icons/tag';
    import type { TileFieldKind } from '#lib/utils/index.ts';

    interface Props {
        kind: TileFieldKind;
    }

    const { kind }: Props = $props();
</script>

{#if kind === 'class'}
    <!-- Class fields cover many classes, so the dot shows a mix of colors. -->
    <span
        class="inline-block size-2 shrink-0 rounded-full bg-gradient-to-br from-rose-500 via-amber-400 to-sky-500 ring-1 ring-white/50"
        aria-hidden="true"
    ></span>
{:else if kind === 'source'}
    <Layers class="size-3 shrink-0" aria-hidden="true" />
{:else if kind === 'tag'}
    <Tag class="size-3 shrink-0" aria-hidden="true" />
{:else if kind === 'filename'}
    <FileText class="size-3 shrink-0" aria-hidden="true" />
{:else}
    <span class="shrink-0 text-xs leading-none" aria-hidden="true">#</span>
{/if}
