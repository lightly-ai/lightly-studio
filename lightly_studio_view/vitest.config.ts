import { defineConfig, mergeConfig } from 'vitest/config';
import viteConfig from './vite.config';

import path from 'path';

const testConfig = defineConfig({
    esbuild: {
        // Transpile all files with ESBuild to remove comments from code coverage.
        // Required for `test.coverage.ignoreEmptyLines` to work:
        include: ['**/*.js', '**/*.jsx', '**/*.mjs', '**/*.ts', '**/*.tsx']
    },
    test: {
        globals: true,
        environment: 'jsdom',
        setupFiles: ['src/setupTests.ts'],
        // Worker threads start faster than the default child processes.
        pool: 'threads',
        // The point-cloud workspace test dynamically imports a Three.js-heavy module
        // (~1s alone); under a loaded machine the default 5s timeout starves it and
        // drags lighter userEvent tests past the limit too. Widen it to stay stable.
        testTimeout: 15000,
        hookTimeout: 15000,
        coverage: {
            provider: 'v8',
            // Also report files that no test loads. The Fast Track coverage guardrail fails a
            // changed file that is not in the report, for example a file with only types.
            include: ['src/**/*.{ts,js,svelte}'],
            exclude: [
                'src/**/*.stories.{ts,js,svelte}',
                // Tests and the helpers of tests and stories. The frontend guide has the names.
                'src/**/*.{test,spec}.{ts,js,svelte}',
                'src/**/*.testHelpers.{ts,svelte.ts}'
            ],
            ignoreEmptyLines: true
        }
    },
    resolve: {
        conditions: ['browser'],
        alias: {
            '@': path.resolve(__dirname, 'src')
        }
    }
});

// The SvelteKit plugin and its options come from vite.config.ts.
export default defineConfig((env) => mergeConfig(viteConfig(env), testConfig));
