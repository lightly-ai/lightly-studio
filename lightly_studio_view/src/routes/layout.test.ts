import { describe, expect, it } from 'vitest';
import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
import { load, ssr } from './+layout';

describe('root +layout.ts', () => {
    it('disables server-side rendering', () => {
        expect(ssr).toBe(false);
    });

    it('provides the shared global storage', async () => {
        const { globalStorage } = await load();

        expect(globalStorage.textEmbedding).toBe(useGlobalStorage().textEmbedding);
    });
});
