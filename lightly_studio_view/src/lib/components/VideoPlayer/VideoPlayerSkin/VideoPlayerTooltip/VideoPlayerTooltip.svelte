<script lang="ts">
    /** Tooltip of a control-bar button; Video.js fills in the label and the shortcut. */
    interface VideoPlayerTooltipProps {
        /** `id` of the button that shows the tooltip. */
        trigger: string;
        /** Other `<media-tooltip>` attributes, such as `delay` or `sticky`. */
        [attribute: string]: unknown;
    }

    const { trigger, ...attributes }: VideoPlayerTooltipProps = $props();
</script>

<media-tooltip
    {trigger}
    side="top"
    class="media-popup media-popup-safe-area media-popup-transition media-popup-surface media-tooltip"
    {...attributes}
>
    <media-tooltip-label></media-tooltip-label>
    <media-tooltip-shortcut class="media-tooltip-shortcut"></media-tooltip-shortcut>
</media-tooltip>
