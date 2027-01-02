// Imported by its own path: the #lib/hooks barrel would load all hooks before the app starts.
import { usePostHog } from '#lib/hooks/usePostHog.ts';
import { ApiError } from './ApiError';
import { client } from './lightly_studio_local/client.gen';

// The user is signed out, the item is deleted, or the feature is not supported.
const EXPECTED_ERROR_STATUSES = [401, 404, 501];
// The GUI requests the tick again without the target frame.
const RECOVERED_ERROR_TYPE = 'transform_unavailable';

/**
 * Reports each unexpected HTTP error of the API client to PostHog.
 *
 * The event has only the error type and the HTTP status. The message and the response body can
 * contain file paths, so they are not sent. Register this after `registerApiErrorInterceptor`,
 * which makes each HTTP error an `ApiError`.
 */
export const registerApiErrorTracking = (): void => {
    client.interceptors.error.use((error) => {
        if (error instanceof ApiError && !isExpectedError(error)) {
            trackApiError(error);
        }
        return error;
    });
};

const isExpectedError = ({ type, status }: ApiError): boolean =>
    EXPECTED_ERROR_STATUSES.includes(status) || type === RECOVERED_ERROR_TYPE;

const trackApiError = ({ type, status }: ApiError): void => {
    const { ready, trackEvent } = usePostHog();
    // Not awaited: a request of the PostHog start can fail, and `ready` waits for that request.
    void ready.then(() => trackEvent('api_request_failed', { error_type: type, status }));
};
