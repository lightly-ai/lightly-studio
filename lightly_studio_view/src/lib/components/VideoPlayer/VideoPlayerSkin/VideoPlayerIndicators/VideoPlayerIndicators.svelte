<script lang="ts">
    /** Short on-screen feedback for volume, full screen, picture-in-picture, seek, and play. */
</script>

<media-status-announcer class="media-status-announcer"></media-status-announcer>
<div class="video-status-indicators">
    <media-volume-indicator class="media-indicator media-volume-indicator">
        <media-volume-indicator-fill class="media-indicator-content media-volume-indicator-fill">
            <media-icon name="volume-high" class="media-volume-indicator-high-icon"></media-icon>
            <media-icon name="volume-low" class="media-volume-indicator-low-icon"></media-icon>
            <media-icon name="volume-off" class="media-volume-indicator-off-icon"></media-icon>
            <media-volume-indicator-value class="media-volume-indicator-value"
            ></media-volume-indicator-value>
        </media-volume-indicator-fill>
    </media-volume-indicator>
    <media-status-indicator
        actions="toggleFullscreen,togglePictureInPicture"
        class="media-indicator media-status-indicator"
    >
        <div class="media-indicator-content media-status-indicator-content">
            <media-icon name="fullscreen-enter" class="media-status-indicator-fullscreen-enter-icon"
            ></media-icon>
            <media-icon name="fullscreen-exit" class="media-status-indicator-fullscreen-exit-icon"
            ></media-icon>
            <media-icon name="pip-enter" class="media-status-indicator-pip-enter-icon"></media-icon>
            <media-icon name="pip-exit" class="media-status-indicator-pip-exit-icon"></media-icon>
            <media-status-indicator-value class="media-status-indicator-value"
            ></media-status-indicator-value>
        </div>
    </media-status-indicator>
    <media-seek-indicator class="media-seek-indicator">
        <media-icon name="chevron" class="media-seek-indicator-icon"></media-icon>
        <media-seek-indicator-value class="media-seek-indicator-value"></media-seek-indicator-value>
    </media-seek-indicator>
    <media-status-indicator actions="togglePaused" class="media-playback-status-indicator">
        <media-icon name="play" class="media-playback-status-indicator-play-icon"></media-icon>
        <media-icon name="pause" class="media-playback-status-indicator-pause-icon"></media-icon>
    </media-status-indicator>
</div>
