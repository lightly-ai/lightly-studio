<script lang="ts">
    /** Current time, seek bar with a time preview on hover, and the remaining time. */
</script>

<media-controls-group class="video-time-slider-group">
    <media-time class="media-time-value video-controls-current-time-value" type="current"
    ></media-time>
    <media-time-slider class="media-slider media-time-slider video-controls-time-slider">
        <media-time-slider-chapters class="media-time-slider-chapters">
            <template>
                <div class="media-time-slider-chapter">
                    <media-slider-track class="media-slider-track media-time-slider-chapter-track">
                        <media-slider-buffer
                            class="media-slider-buffer media-time-slider-chapter-layer"
                        ></media-slider-buffer>
                        <media-slider-fill class="media-slider-fill media-time-slider-chapter-layer"
                        ></media-slider-fill>
                    </media-slider-track>
                </div>
            </template>
        </media-time-slider-chapters>
        <media-slider-thumb class="media-slider-thumb media-time-slider-thumb"></media-slider-thumb>
        <media-slider-preview class="media-slider-preview" overflow="visible">
            <div class="media-slider-preview-content media-time-slider-preview-content">
                <media-slider-value class="media-time-slider-value" type="pointer"
                ></media-slider-value>
            </div>
        </media-slider-preview>
    </media-time-slider>
    <media-time
        class="media-time-toggle video-controls-remaining-time-value"
        type="remaining"
        toggle
    ></media-time>
</media-controls-group>
