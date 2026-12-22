import { describe, expect, it, vi } from 'vitest';

vi.mock('#lib/api/registerApiErrorInterceptor.ts', () => ({
    registerApiErrorInterceptor: vi.fn()
}));
vi.mock('#lib/api/registerApiErrorTracking.ts', () => ({
    registerApiErrorTracking: vi.fn()
}));

const { registerApiErrorInterceptor } = await import('#lib/api/registerApiErrorInterceptor.ts');
const { registerApiErrorTracking } = await import('#lib/api/registerApiErrorTracking.ts');

describe('hooks.client', () => {
    it('registers the API error interceptor, then the API error tracking', async () => {
        await import('./hooks.client');

        expect(registerApiErrorInterceptor).toHaveBeenCalledOnce();
        expect(registerApiErrorTracking).toHaveBeenCalledOnce();
        expect(registerApiErrorTracking).toHaveBeenCalledAfter(
            vi.mocked(registerApiErrorInterceptor)
        );
    });
});
