<script lang="ts">
    import Layers from '@lucide/svelte/icons/layers';
    import Tag from '@lucide/svelte/icons/tag';
    import { useAnnotationCollectionsFilter } from '$lib/hooks/useAnnotationCollectionsFilter/useAnnotationCollectionsFilter';
    import { useCustomLabelColors } from '$lib/hooks/useCustomLabelColors';
    import { useCustomSourceColors } from '$lib/hooks/useCustomSourceColors';
    import { useSettings } from '$lib/hooks/useSettings';
    import type { TileFieldKind } from '$lib/hooks/useTileFields/useTileFields';
    import { getColorByLabel, getColorBySource, resolveEffectiveColorBySource } from '$lib/utils';

    interface Props {
        kind: TileFieldKind;
        /** The annotation class or source name that picks the color. Generic fields have none. */
        name?: string;
        /** A ready color, for chips that already know it. Wins over the one picked by name. */
        color?: string;
    }

    const { kind, name, color: givenColor }: Props = $props();

    const { customLabelColorsStore } = useCustomLabelColors();
    const { customSourceColorsStore } = useCustomSourceColors();
    const { multipleSourcesVisible } = useAnnotationCollectionsFilter();
    const { enforceColoringByClassStore } = useSettings();

    // The stores hold custom colors and the label store is refreshed when the class color order
    // changes, so reading them keeps the color in step with boxes and plots.
    const nameColor = $derived.by(() => {
        if (!name) return undefined;
        if (kind === 'source') {
            return $customSourceColorsStore[name]?.color ?? getColorBySource(name).color;
        }
        return $customLabelColorsStore ? getColorByLabel(name).color : undefined;
    });
    const color = $derived(givenColor ?? nameColor);
    // Sources have a color only while boxes are colored by source, as in the side menu.
    const showSourceColor = $derived(
        resolveEffectiveColorBySource({
            multipleSourcesVisible: $multipleSourcesVisible,
            enforceColoringByClass: $enforceColoringByClassStore
        })
    );
</script>

{#if kind === 'class'}
    <!-- The generic class field has no single class, so its dot shows a mix of colors. -->
    <span
        class="inline-block size-2 shrink-0 rounded-full ring-1 ring-white/50 {color
            ? ''
            : 'bg-gradient-to-br from-rose-500 via-amber-400 to-sky-500'}"
        style:background-color={color}
        aria-hidden="true"
    ></span>
{:else if kind === 'source'}
    <Layers class="size-3 shrink-0" aria-hidden="true" />
    {#if color && showSourceColor}
        <span
            class="inline-block size-2 shrink-0 rounded-sm ring-1 ring-white/50"
            style:background-color={color}
            aria-hidden="true"
        ></span>
    {/if}
{:else if kind === 'tag'}
    <Tag class="size-3 shrink-0" aria-hidden="true" />
{:else}
    <span class="shrink-0 text-xs leading-none" aria-hidden="true">#</span>
{/if}
