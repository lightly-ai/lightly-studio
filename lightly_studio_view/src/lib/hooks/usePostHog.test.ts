import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('$app/env', () => ({
    browser: true
}));

vi.mock('#lib/version.json', () => ({
    version: '1.2.3'
}));

const INSTALL_ID = '0199f1a2-b775-76b8-9b09-c2fd260c67c1';
// A distinct id posthog generates for an anonymous visitor, before anyone identifies.
const ANONYMOUS_ID = '0198aaaa-0000-7000-8000-000000000000';
const CONFIG = {
    install_id: INSTALL_ID,
    posthog_key: 'prod-key',
    posthog_host: 'https://eu.i.posthog.com'
};

const mockInit = vi.fn();
const mockCapture = vi.fn();
const mockRegister = vi.fn();
const mockIdentify = vi.fn();
const mockGetDistinctId = vi.fn();
const mockCaptureException = vi.fn();

vi.mock('posthog-js', () => ({
    default: {
        init: (...args: unknown[]) => mockInit(...args),
        capture: (...args: unknown[]) => mockCapture(...args),
        register: (...args: unknown[]) => mockRegister(...args),
        identify: (...args: unknown[]) => mockIdentify(...args),
        get_distinct_id: () => mockGetDistinctId(),
        captureException: (...args: unknown[]) => mockCaptureException(...args)
    }
}));

// Mocked at the module registry rather than spied on, so it survives the vi.resetModules() the
// tests below need to get an uninitialized hook.
const mockGetFeatures = vi.fn();
const mockGetAnalyticsConfig = vi.fn();

vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', () => ({
    getFeatures: (...args: unknown[]) => mockGetFeatures(...args),
    getAnalyticsConfig: (...args: unknown[]) => mockGetAnalyticsConfig(...args)
}));

describe('usePostHog', () => {
    beforeEach(() => {
        mockInit.mockClear();
        mockCapture.mockClear();
        mockRegister.mockClear();
        mockIdentify.mockClear();
        mockCaptureException.mockClear();
        mockGetDistinctId.mockReset();
        // Nobody identified yet is the common OSS case: posthog holds an anonymous id.
        mockGetDistinctId.mockReturnValue(ANONYMOUS_ID);
        mockGetFeatures.mockReset();
        mockGetFeatures.mockResolvedValue({ data: ['analytics'] });
        mockGetAnalyticsConfig.mockReset();
        mockGetAnalyticsConfig.mockResolvedValue({ data: CONFIG });
    });

    it('should initialize PostHog with correct configuration', async () => {
        const { ready } = await freshPostHog();
        await ready;
        // Import after freshPostHog(): the module reset makes new function objects.
        const { keepOnlyExceptionTypes, removeUrlDetails } = await import('./usePostHog.helpers');

        expect(mockInit).toHaveBeenCalledWith('prod-key', {
            api_host: 'https://eu.i.posthog.com',
            person_profiles: 'identified_only',
            capture_pageview: true,
            capture_pageleave: true,
            capture_exceptions: {
                capture_unhandled_errors: true,
                capture_unhandled_rejections: true,
                capture_console_errors: false
            },
            enable_recording_console_log: false,
            disable_capture_url_hashes: true,
            before_send: [keepOnlyExceptionTypes, removeUrlDetails]
        });
        expect(mockRegister).toHaveBeenCalledWith({ app_version: '1.2.3' });
    });

    it('should identify with the backend install id when the visitor is anonymous', async () => {
        mockGetDistinctId.mockReturnValue(ANONYMOUS_ID);

        const { ready } = await freshPostHog();
        await ready;

        expect(mockIdentify).toHaveBeenCalledWith(INSTALL_ID);
    });

    it('should keep an enterprise user identified by email instead of the install id', async () => {
        mockGetDistinctId.mockReturnValue('user@lightly.ai');

        const { ready } = await freshPostHog();
        await ready;

        expect(mockInit).toHaveBeenCalled();
        expect(mockIdentify).not.toHaveBeenCalled();
    });

    it('should reconcile a stale install id to the current one', async () => {
        mockGetDistinctId.mockReturnValue('0199aaaa-b775-76b8-9b09-000000000000');

        const { ready } = await freshPostHog();
        await ready;

        expect(mockIdentify).toHaveBeenCalledWith(INSTALL_ID);
    });

    it('should not initialize when the config request fails', async () => {
        mockGetAnalyticsConfig.mockRejectedValue(new Error('API Error'));

        const { ready } = await freshPostHog();
        await ready;

        expect(mockInit).not.toHaveBeenCalled();
        expect(mockIdentify).not.toHaveBeenCalled();
    });

    it('should report to the project the backend picks', async () => {
        mockGetAnalyticsConfig.mockResolvedValue({
            data: { ...CONFIG, posthog_key: 'dev-key' }
        });

        await (
            await freshPostHog()
        ).ready;

        expect(mockInit).toHaveBeenCalledWith('dev-key', expect.anything());
    });

    it('should track events after initialization', async () => {
        const { ready, trackEvent } = await freshPostHog();
        await ready;
        trackEvent('test_event', { test: 'data' });

        expect(mockCapture).toHaveBeenCalledWith('test_event', { test: 'data' });
    });

    it('should initialize once when usePostHog is called twice', async () => {
        vi.resetModules();
        const { usePostHog } = await import('./usePostHog');
        const { ready: ready1 } = usePostHog();
        const { ready: ready2 } = usePostHog();

        await Promise.all([ready1, ready2]);

        expect(mockInit).toHaveBeenCalledTimes(1);
    });

    it('should not initialize when the backend reports analytics as off', async () => {
        mockGetFeatures.mockResolvedValue({ data: [] });

        await (
            await freshPostHog()
        ).ready;

        expect(mockInit).not.toHaveBeenCalled();
    });

    it('should request the config while the feature flags are still in flight', async () => {
        // Serializing the two requests doubles the window in which events are dropped.
        let resolveFeatures: (features: unknown) => void = () => {};
        mockGetFeatures.mockReturnValue(new Promise((resolve) => (resolveFeatures = resolve)));

        const { ready } = await freshPostHog();
        await Promise.resolve();

        expect(mockGetAnalyticsConfig).toHaveBeenCalled();

        resolveFeatures({ data: ['analytics'] });
        await ready;
        expect(mockInit).toHaveBeenCalled();
    });

    it('should not initialize when the features request fails', async () => {
        mockGetFeatures.mockRejectedValue(new Error('API Error'));

        await (
            await freshPostHog()
        ).ready;

        expect(mockInit).not.toHaveBeenCalled();
    });

    describe('captureException', () => {
        it('should send an error after initialization', async () => {
            const { usePostHog, captureException } = await freshModule();
            await usePostHog().ready;
            const error = new Error('boom');

            captureException(error);

            expect(mockCaptureException).toHaveBeenCalledExactlyOnceWith(error);
        });

        it('should send an early error after it identifies the visitor', async () => {
            const { usePostHog, captureException } = await freshModule();
            const error = new Error('boom');
            captureException(error);
            expect(mockCaptureException).not.toHaveBeenCalled();

            await usePostHog().ready;

            expect(mockCaptureException).toHaveBeenCalledExactlyOnceWith(error);
            expect(mockIdentify).toHaveBeenCalledBefore(mockCaptureException);
        });

        it('should keep only the first 10 early errors', async () => {
            const { usePostHog, captureException } = await freshModule();
            const errors = Array.from({ length: 11 }, (_, index) => new Error(`boom ${index}`));
            errors.forEach((error) => captureException(error));

            await usePostHog().ready;

            expect(mockCaptureException.mock.calls).toEqual(
                errors.slice(0, 10).map((error) => [error])
            );
        });

        it('should send nothing when analytics is off', async () => {
            mockGetFeatures.mockResolvedValue({ data: [] });
            const { usePostHog, captureException } = await freshModule();
            captureException(new Error('early'));
            await usePostHog().ready;

            captureException(new Error('late'));

            expect(mockCaptureException).not.toHaveBeenCalled();
        });
    });
});

/** Load a hook that has not been initialized yet, since the flag is module scoped. */
const freshPostHog = async () => (await freshModule()).usePostHog();

const freshModule = async () => {
    vi.resetModules();
    return import('./usePostHog');
};
