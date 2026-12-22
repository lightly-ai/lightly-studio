import { usePostHog } from '#lib/hooks/usePostHog.ts';
import { ApiError } from './ApiError';
import { client } from './lightly_studio_local/client.gen';

// The user is signed out, or the item is deleted.
const EXPECTED_ERROR_STATUSES = [401, 404];

/**
 * Reports each unexpected HTTP error of the API client to PostHog.
 *
 * The event has only the error type and the HTTP status. The message and the response body can
 * contain file paths, so they are not sent. Register this after `registerApiErrorInterceptor`,
 * which makes each HTTP error an `ApiError`.
 */
export const registerApiErrorTracking = (): void => {
    client.interceptors.error.use((error) => {
        if (error instanceof ApiError && !EXPECTED_ERROR_STATUSES.includes(error.status)) {
            trackApiError(error);
        }
        return error;
    });
};

const trackApiError = ({ type, status }: ApiError): void => {
    const { ready, trackEvent } = usePostHog();
    // Not awaited: a request of the PostHog start can fail, and `ready` waits for that request.
    void ready.then(() => trackEvent('api_request_failed', { error_type: type, status }));
};
