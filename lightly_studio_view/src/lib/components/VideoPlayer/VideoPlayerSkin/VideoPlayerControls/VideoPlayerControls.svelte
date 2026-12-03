<script lang="ts">
    /**
     * Center buttons and the floating control bar: play, volume, seek bar, settings,
     * picture-in-picture, and full screen.
     */
    import VideoPlayerCenterControls from '../VideoPlayerCenterControls/VideoPlayerCenterControls.svelte';
    import VideoPlayerTooltip from '../VideoPlayerTooltip/VideoPlayerTooltip.svelte';
    import VideoPlayerTimeSlider from '../VideoPlayerTimeSlider/VideoPlayerTimeSlider.svelte';
    import VideoPlayerSettingsMenu from '../VideoPlayerSettingsMenu/VideoPlayerSettingsMenu.svelte';

    const id = $props.id();
    const playId = `${id}-play`;
    const muteId = `${id}-mute`;
    const volumeId = `${id}-volume`;
    const pipId = `${id}-pip`;
    const fullscreenId = `${id}-fullscreen`;
</script>

<media-controls>
    <VideoPlayerCenterControls />
    <media-controls-backdrop class="video-controls-backdrop"></media-controls-backdrop>
    <media-controls-content class="video-controls video-controls-content">
        <media-tooltip-group>
            <media-controls-group class="video-controls-primary video-controls-compact-primary">
                <media-play-button class="media-button media-play-button" id={playId}>
                    <media-icon
                        name="restart"
                        class="media-button-icon media-play-button-restart-icon"
                    ></media-icon>
                    <media-icon name="play" class="media-button-icon media-play-button-play-icon"
                    ></media-icon>
                    <media-icon name="pause" class="media-button-icon media-play-button-pause-icon"
                    ></media-icon>
                </media-play-button>
                <VideoPlayerTooltip trigger={playId} />
                <media-mute-button
                    commandfor={volumeId}
                    class="media-button media-mute-button video-controls-volume-button"
                    id={muteId}
                >
                    <media-icon
                        name="volume-off"
                        class="media-button-icon media-mute-button-off-icon"
                    ></media-icon>
                    <media-icon
                        name="volume-low"
                        class="media-button-icon media-mute-button-low-icon"
                    ></media-icon>
                    <media-icon
                        name="volume-high"
                        class="media-button-icon media-mute-button-high-icon"
                    ></media-icon>
                </media-mute-button>
                <VideoPlayerTooltip trigger={muteId} delay="0" disabled sticky />
                <media-volume-popover
                    open-on-hover
                    delay="200"
                    close-delay="100"
                    side="top"
                    class="media-popup media-popup-safe-area media-popup-transition media-popup-surface media-volume-popover"
                    id={volumeId}
                >
                    <media-volume-slider
                        class="media-slider media-volume-slider"
                        thumb-alignment="edge"
                        orientation="vertical"
                    >
                        <media-slider-track class="media-slider-track">
                            <media-slider-fill class="media-slider-fill"></media-slider-fill>
                        </media-slider-track>
                        <media-slider-thumb class="media-slider-thumb media-volume-slider-thumb"
                        ></media-slider-thumb>
                    </media-volume-slider>
                </media-volume-popover>
                <VideoPlayerTimeSlider />
                <VideoPlayerSettingsMenu />
            </media-controls-group>
            <media-controls-group class="video-controls-secondary video-controls-top-controls">
                <media-pip-button class="media-button media-pip-button" id={pipId}>
                    <media-icon
                        name="pip-enter"
                        class="media-button-icon media-pip-button-enter-icon"
                    ></media-icon>
                    <media-icon name="pip-exit" class="media-button-icon media-pip-button-exit-icon"
                    ></media-icon>
                </media-pip-button>
                <VideoPlayerTooltip trigger={pipId} />
                <media-fullscreen-button
                    class="media-button media-fullscreen-button"
                    id={fullscreenId}
                >
                    <media-icon
                        name="fullscreen-enter"
                        class="media-button-icon media-fullscreen-button-enter-icon"
                    ></media-icon>
                    <media-icon
                        name="fullscreen-exit"
                        class="media-button-icon media-fullscreen-button-exit-icon"
                    ></media-icon>
                </media-fullscreen-button>
                <VideoPlayerTooltip trigger={fullscreenId} />
            </media-controls-group>
        </media-tooltip-group>
    </media-controls-content>
</media-controls>
