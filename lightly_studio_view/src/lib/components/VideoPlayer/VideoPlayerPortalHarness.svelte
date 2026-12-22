<script lang="ts">
    import { untrack } from 'svelte';
    import { providePortalTarget, type PortalTarget } from '#lib/contexts/PortalTarget.ts';
    import VideoPlayer from './VideoPlayer.svelte';

    interface Props {
        portalTarget: PortalTarget;
    }

    const { portalTarget }: Props = $props();

    const initialPortalTarget = untrack(() => portalTarget);
    providePortalTarget(() => initialPortalTarget);
</script>

<VideoPlayer src="test-video.mp4" />
