import { defineEnvVars } from '@sveltejs/kit/env';

export const variables = defineEnvVars({
    PUBLIC_VIDEOS_FRAMES_MEDIA_URL: { public: true, static: true },
    PUBLIC_SAMPLES_URL: { public: true, static: true },
    PUBLIC_VIDEOS_MEDIA_URL: { public: true, static: true },
    PUBLIC_LIGHTLY_STUDIO_API_URL: { public: true, static: true }
});
