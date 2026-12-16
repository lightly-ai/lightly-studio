import { defineConfig } from 'vitest/config';
import { loadEnv } from 'vite';
import { sveltekit } from '@sveltejs/kit/vite';

interface VendorChunk {
    chunkName: string;
    idPatterns: string[];
}

// The Vite 6 default. Vite 7 raised the default to 'baseline-widely-available', which drops
// Chrome, Edge, and Firefox before version 111 and Safari before 16.4.
const BROWSER_TARGETS = ['es2020', 'edge88', 'firefox78', 'chrome87', 'safari14'];

// The first chunk with a matching pattern gets the module, so the catch-all `vendor` is last.
const VENDOR_CHUNKS: VendorChunk[] = [
    // Keep the preload helper in the base vendor chunk to avoid circular initialization.
    { chunkName: 'vendor', idPatterns: ['vite/preload-helper'] },
    { chunkName: 'vendor-embedding-atlas', idPatterns: ['node_modules/embedding-atlas'] },
    { chunkName: 'vendor-apache-arrow', idPatterns: ['node_modules/apache-arrow'] },
    // Monaco has its own chunk to stay lazy. Only the dynamically imported QueryEditorPanel
    // loads it, while posthog-js keeps the `vendor` chunk on every route.
    { chunkName: 'vendor-monaco', idPatterns: ['node_modules/monaco-editor'] },
    { chunkName: 'vendor-d3', idPatterns: ['node_modules/d3-'] },
    { chunkName: 'vendor-echarts', idPatterns: ['node_modules/echarts', 'node_modules/zrender'] },
    { chunkName: 'vendor-tanstack', idPatterns: ['node_modules/@tanstack'] },
    {
        chunkName: 'vendor-svelte-ui',
        idPatterns: ['node_modules/svelte-', 'node_modules/bits-ui', 'node_modules/paneforge']
    },
    { chunkName: 'vendor-lodash', idPatterns: ['node_modules/lodash'] },
    { chunkName: 'vendor', idPatterns: ['node_modules'] }
];

export default defineConfig(({ mode }) => {
    const env = loadEnv(mode, process.cwd(), 'PUBLIC_');
    return {
        plugins: [sveltekit()],
        server: {
            proxy: {
                '/images': {
                    // Canvas pixel access needs same-origin images during frontend development.
                    target: env.PUBLIC_SAMPLES_URL || 'http://localhost:8001/images',
                    rewrite: (path) => path.replace(/^\/images/, ''),
                    changeOrigin: true
                }
            }
        },

        build: {
            target: BROWSER_TARGETS,
            sourcemap: process.env.SOURCEMAP ? 'hidden' : false,
            rollupOptions: {
                output: {
                    manualChunks(id) {
                        return VENDOR_CHUNKS.find(({ idPatterns }) =>
                            idPatterns.some((pattern) => id.includes(pattern))
                        )?.chunkName;
                    }
                }
            },
            chunkSizeWarningLimit: 500
        },

        test: {
            include: ['src/**/*.{test,spec}.{js,ts}']
        }
    };
});
