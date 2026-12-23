import type { NavigationEvent } from '@sveltejs/kit';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '#lib/api/ApiError.ts';

const mockCaptureException = vi.fn();
vi.mock('#lib/hooks/usePostHog.ts', () => ({
    captureException: (...args: unknown[]) => mockCaptureException(...args)
}));
vi.mock('#lib/api/registerApiErrorInterceptor.ts', () => ({
    registerApiErrorInterceptor: vi.fn()
}));
vi.mock('#lib/api/registerApiErrorTracking.ts', () => ({
    registerApiErrorTracking: vi.fn()
}));

const { registerApiErrorInterceptor } = await import('#lib/api/registerApiErrorInterceptor.ts');
const { registerApiErrorTracking } = await import('#lib/api/registerApiErrorTracking.ts');
const { handleError } = await import('./hooks.client');

const event = {} as NavigationEvent;

describe('hooks.client', () => {
    it('registers the API error interceptor, then the API error tracking', async () => {
        vi.resetModules();
        await import('./hooks.client');

        expect(registerApiErrorInterceptor).toHaveBeenCalledOnce();
        expect(registerApiErrorTracking).toHaveBeenCalledOnce();
        expect(registerApiErrorTracking).toHaveBeenCalledAfter(
            vi.mocked(registerApiErrorInterceptor)
        );
    });
});

describe('handleError', () => {
    beforeEach(() => {
        mockCaptureException.mockClear();
        vi.spyOn(console, 'error').mockImplementation(() => {});
    });

    it('reports a crash', () => {
        const error = new TypeError("Cannot read properties of undefined (reading 'fetch')");

        const pageError = handleError({ kind: 'unknown', error, event });

        expect(mockCaptureException).toHaveBeenCalledWith(error);
        expect(console.error).toHaveBeenCalledWith(error);
        expect(pageError).toEqual({ message: 'An unexpected error occurred' });
    });

    it.each([
        ['Chrome', 'Failed to fetch'],
        ['Chrome with the host', 'Failed to fetch (localhost:8001)'],
        ['Firefox', 'NetworkError when attempting to fetch resource.'],
        ['Safari', 'Load failed'],
        ['Firefox for a response that stops', 'Error in input stream'],
        [
            'Chrome for a route',
            'Failed to fetch dynamically imported module: http://localhost:8001/_app/12.js'
        ],
        [
            'Firefox for a route',
            'error loading dynamically imported module: http://localhost:8001/_app/12.js'
        ],
        ['Safari for a route', 'Importing a module script failed.']
    ])('gives status 503 for a network error in %s', (_, message) => {
        const pageError = handleError({ kind: 'unknown', error: new TypeError(message), event });

        expect(pageError).toMatchObject({ status: 503 });
        expect(mockCaptureException).not.toHaveBeenCalled();
    });

    it('keeps the status and the message of an API error', () => {
        const error = new ApiError('Collection not found', 404);

        const pageError = handleError({ kind: 'unknown', error, event });

        expect(pageError).toEqual({ status: 404, message: 'Collection not found' });
        expect(mockCaptureException).not.toHaveBeenCalled();
    });

    it('does not report an unknown address', () => {
        const error = { status: 404, message: 'Not Found' };

        const pageError = handleError({ kind: 'framework', error, event });

        expect(pageError).toBeUndefined();
        expect(mockCaptureException).not.toHaveBeenCalled();
    });
});
