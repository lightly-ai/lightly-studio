import type { ImageView, VideoView } from '#lib/api/lightly_studio_local/index.ts';

export function isVideoView(view?: ImageView | VideoView | null): view is VideoView {
    return view?.type === 'video';
}
