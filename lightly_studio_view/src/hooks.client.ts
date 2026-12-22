import type { HandleClientError } from '@sveltejs/kit/hooks';
import { ApiError } from '#lib/api/ApiError.ts';
import { registerApiErrorInterceptor } from '#lib/api/registerApiErrorInterceptor.ts';
// Imported by its own path: the #lib/hooks barrel would load all hooks before the app starts.
import { captureException } from '#lib/hooks/usePostHog.ts';

const SERVICE_UNAVAILABLE = 503;

// The messages of `fetch` in Chrome, Firefox and Safari. Other type errors are bugs.
const NETWORK_ERROR_MESSAGE =
    /^(Failed to fetch( \(.*\))?|NetworkError when attempting to fetch resource\.|Load failed)$/;

// Registered here, not in a component, so it also covers requests from `load` functions, which
// run before the root layout.
registerApiErrorInterceptor();

/**
 * Gives the error page the status and the message of an error, and reports crashes.
 *
 * SvelteKit calls this for the errors of components and of `load` functions. Without it, each of
 * them has status 500, so the error page cannot tell a crash from an API that is not reachable.
 */
export const handleError: HandleClientError = ({ kind, error }) => {
    if (kind !== 'unknown') return;
    console.error(error);

    if (error instanceof ApiError) return { status: error.status, message: error.message };
    if (isNetworkError(error)) {
        return { status: SERVICE_UNAVAILABLE, message: 'The API is not reachable' };
    }

    captureException(error);
    return { message: 'An unexpected error occurred' };
};

const isNetworkError = (error: unknown): boolean =>
    error instanceof TypeError && NETWORK_ERROR_MESSAGE.test(error.message);
