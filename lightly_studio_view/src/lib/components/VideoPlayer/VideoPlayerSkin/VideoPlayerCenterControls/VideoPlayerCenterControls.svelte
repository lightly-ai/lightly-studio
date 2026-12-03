<script lang="ts">
    /** Large seek-back, play, and seek-forward buttons in the center of the video. */
</script>

<media-buffering-indicator class="video-controls-center-buffering">
    <media-controls-group class="video-controls-center">
        <media-seek-button
            class="media-button media-seek-button video-controls-center-button video-controls-center-seek"
            seconds="-10"
        >
            <div class="media-seek-button-content">
                <media-icon name="seek" class="media-button-icon media-seek-button-backward-icon"
                ></media-icon>
                <span class="media-seek-button-label media-seek-button-backward-label">10</span>
            </div>
        </media-seek-button>
        <media-play-button
            class="media-button media-play-button video-controls-center-button video-controls-center-play"
        >
            <media-icon name="restart" class="media-button-icon media-play-button-restart-icon"
            ></media-icon>
            <media-icon name="play" class="media-button-icon media-play-button-play-icon"
            ></media-icon>
            <media-icon name="pause" class="media-button-icon media-play-button-pause-icon"
            ></media-icon>
        </media-play-button>
        <media-seek-button
            class="media-button media-seek-button video-controls-center-button video-controls-center-seek"
            seconds="10"
        >
            <div class="media-seek-button-content">
                <media-icon name="seek" class="media-button-icon"></media-icon>
                <span class="media-seek-button-label media-seek-button-forward-label">10</span>
            </div>
        </media-seek-button>
    </media-controls-group>
</media-buffering-indicator>
