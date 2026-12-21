import { PUBLIC_VIDEOS_MEDIA_URL } from '$env/static/public';

export const getVideoURLById = (videoId: string): string => `${PUBLIC_VIDEOS_MEDIA_URL}/${videoId}`;

// The server sends larger ranges for detail playback, because the user watches the full video.
export const getDetailVideoURLById = (videoId: string): string =>
    `${getVideoURLById(videoId)}?playback=detail`;
