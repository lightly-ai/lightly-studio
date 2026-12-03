let loading: Promise<unknown> | undefined;

/**
 * Loads the Video.js elements and skin styles once. They are large, so they load only when a
 * video player shows. After a failed load, the next call tries again.
 */
export function loadVideoPlayerElements(): Promise<unknown> {
    loading ??= import('./VideoPlayerSkin/registerVideoPlayerElements').catch((error) => {
        loading = undefined;
        throw error;
    });
    return loading;
}
