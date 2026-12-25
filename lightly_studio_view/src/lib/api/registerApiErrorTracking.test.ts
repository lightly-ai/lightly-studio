import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from './ApiError';
import { client } from './lightly_studio_local/client.gen';
import { registerApiErrorTracking } from './registerApiErrorTracking';

const { trackEvent, usePostHog } = vi.hoisted(() => ({
    trackEvent: vi.fn(),
    usePostHog: vi.fn()
}));
vi.mock('#lib/hooks/usePostHog.ts', () => ({ usePostHog }));

// setupTests.ts registers the interceptor that makes the ApiError.
registerApiErrorTracking();

const getWithError = (body: unknown, status: number) =>
    client.get({
        url: '/items',
        fetch: vi.fn().mockResolvedValue(Response.json(body, { status }))
    });

describe('registerApiErrorTracking', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        usePostHog.mockReturnValue({ ready: Promise.resolve(true), trackEvent });
    });

    it('sends only the error type and the status, and keeps the error', async () => {
        const message = 'Cannot read /home/user/drive.mcap';

        const { error } = await getWithError(
            { detail: { type: 'invalid_recording', message } },
            400
        );

        expect(error).toBeInstanceOf(ApiError);
        expect(error).toMatchObject({ message, type: 'invalid_recording', status: 400 });
        expect(trackEvent.mock.calls).toEqual([
            ['api_request_failed', { error_type: 'invalid_recording', status: 400 }]
        ]);
    });

    it.each([401, 404, 501])('does not report the expected status %i', async (status) => {
        await getWithError({ detail: 'Expected' }, status);

        expect(usePostHog).not.toHaveBeenCalled();
    });

    it('does not report an unavailable transform, and keeps the error', async () => {
        const { error } = await getWithError(
            { detail: { type: 'transform_unavailable', message: 'No transform' } },
            400
        );

        expect(error).toMatchObject({ type: 'transform_unavailable', status: 400 });
        expect(usePostHog).not.toHaveBeenCalled();
    });

    it('returns the error before PostHog is ready, and sends the event after', async () => {
        let resolveReady: (isReady: boolean) => void = () => {};
        const ready = new Promise<boolean>((resolve) => (resolveReady = resolve));
        usePostHog.mockReturnValue({ ready, trackEvent });

        await getWithError('Internal Server Error', 500);
        expect(trackEvent).not.toHaveBeenCalled();

        resolveReady(true);
        await ready;
        expect(trackEvent).toHaveBeenCalledOnce();
    });
});
