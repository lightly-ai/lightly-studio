<script lang="ts">
    /**
     * YouTube keyboard keys and pointer gestures. The keys work while the focus is in the
     * player, so the arrow keys outside the player still go to the previous or next video.
     */
</script>

<media-hotkey keys="Space" action="togglePaused"></media-hotkey>
<media-hotkey keys="k" action="togglePaused"></media-hotkey>
<media-hotkey keys="m" action="toggleMuted"></media-hotkey>
<media-hotkey keys="ArrowRight" action="seekStep"></media-hotkey>
<media-hotkey keys="ArrowLeft" action="seekStep"></media-hotkey>
<media-hotkey keys="l" action="seekStep"></media-hotkey>
<media-hotkey keys="j" action="seekStep"></media-hotkey>
<media-hotkey keys="ArrowUp" action="volumeStep"></media-hotkey>
<media-hotkey keys="ArrowDown" action="volumeStep"></media-hotkey>
<media-hotkey keys="0-9" action="seekToPercent"></media-hotkey>
<media-hotkey keys="Home" action="seekToPercent" value="0"></media-hotkey>
<media-hotkey keys="End" action="seekToPercent" value="100"></media-hotkey>
<media-hotkey keys="&gt;" action="speedUp"></media-hotkey>
<media-hotkey keys="&lt;" action="speedDown"></media-hotkey>
<media-hotkey keys="f" action="toggleFullscreen"></media-hotkey>
<media-hotkey keys="i" action="togglePictureInPicture"></media-hotkey>
<media-gesture type="tap" action="togglePaused" pointer="mouse" region="center"></media-gesture>
<media-gesture type="tap" action="toggleControls" pointer="touch"></media-gesture>
<media-gesture type="doubletap" action="seekStep" region="left"></media-gesture>
<media-gesture type="doubletap" action="toggleFullscreen" region="center"></media-gesture>
<media-gesture type="doubletap" action="seekStep" region="right"></media-gesture>
