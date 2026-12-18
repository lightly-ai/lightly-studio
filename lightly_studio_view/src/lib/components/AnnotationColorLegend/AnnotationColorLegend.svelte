<script lang="ts">
    import {
        hasMinimumRole,
        useAuth,
        useClassColorPicker,
        useSaveAnnotationClassColor
    } from '#lib/hooks/index.ts';
    import { useCustomLabelColors } from '#lib/hooks/useCustomLabelColors.ts';
    import { getColorByLabel } from '#lib/utils/index.ts';
    import { ColorPicker } from '../ui/color-picker';

    const {
        labelName,
        className,
        selected = false,
        testId
    }: {
        labelName: string;
        className: string;
        selected: boolean;
        testId?: string;
    } = $props();

    const { user } = useAuth();
    // Changing a class color is editor-only in enterprise. Others see the color only.
    const canChangeColor = $derived(hasMinimumRole(user?.role, 'editor'));

    const { customLabelColorsStore } = useCustomLabelColors();
    const { saveClassColor } = useSaveAnnotationClassColor();
    const picker = useClassColorPicker(() => labelName, {
        onCommit: (color) => saveClassColor(labelName, color)
    });

    const colorInfos = $derived.by(() => {
        const colors = $customLabelColorsStore;
        const out: Record<string, { borderColor: string; backgroundColor: string }> = {};

        for (const label of Object.keys(colors)) {
            const custom = colors[label];
            out[label] = {
                borderColor: custom.color,
                backgroundColor: getColorByLabel(label, selected ? 1 : 0.4).color
            };
        }
        return out;
    });
</script>

{#snippet swatch(cursorClass: string)}
    <div
        class={`${className} ${cursorClass} rounded-sm border`}
        style={`
            border-color: ${colorInfos[labelName]?.borderColor ?? getColorByLabel(labelName).color};
            background-color: ${
                colorInfos[labelName]?.backgroundColor ??
                getColorByLabel(labelName, selected ? 1 : 0.4).color
            };
        `}
    ></div>
{/snippet}

<div class="color-picker-container" data-testid={testId}>
    {#if canChangeColor}
        <ColorPicker
            initialColor={picker.initialColor}
            initialAlpha={picker.initialAlpha}
            triggerLabel={`Change the color of ${labelName}`}
            onChange={picker.setColor}
            onClose={picker.finishColorChange}
        >
            {@render swatch('cursor-pointer')}
        </ColorPicker>
    {:else}
        {@render swatch('')}
    {/if}
</div>
