<script lang="ts">
    import { useCustomLabelColors } from '#lib/hooks/useCustomLabelColors.ts';
    import { useCustomSourceColors } from '#lib/hooks/useCustomSourceColors/index.ts';
    import { getColorByLabel, getColorBySource } from '#lib/utils/index.ts';

    // The color of a class or annotation source, as the canvas draws it.
    interface Props {
        label: string;
        /** Classes and sources keep their custom colors apart. */
        kind?: 'class' | 'source';
        /** A filled dot, or the outline of a box. */
        shape?: 'dot' | 'box';
        testId?: string;
    }

    const { label, kind = 'class', shape = 'dot', testId }: Props = $props();
    const { customLabelColorsStore } = useCustomLabelColors();
    const { customSourceColorsStore } = useCustomSourceColors();
    // The helpers read the stores once. Reading them here redraws the dot on a color change.
    const color = $derived.by(() => {
        void $customLabelColorsStore;
        void $customSourceColorsStore;
        return kind === 'source' ? getColorBySource(label).color : getColorByLabel(label).color;
    });
</script>

{#if shape === 'box'}
    <span
        class="inline-block size-2.5 shrink-0 rounded-sm border-2"
        style:border-color={color}
        data-testid={testId}
    ></span>
{:else}
    <span
        class="inline-block size-2 shrink-0 rounded-full"
        style:background-color={color}
        data-testid={testId}
    ></span>
{/if}
