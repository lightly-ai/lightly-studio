import adapter from '@sveltejs/adapter-static';
import { defineConfig } from 'vitest/config';
import { loadEnv } from 'vite';
import { sveltekit } from '@sveltejs/kit/vite';

interface VendorChunk {
    chunkName: string;
    idPatterns: string[];
}

// SvelteKit needs its client runtime in a chunk of its own: the entry loads it with a
// dynamic import, and the build fails when both are in one chunk.
const SVELTEKIT_RUNTIME = 'node_modules/@sveltejs/kit/';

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
        plugins: [
            sveltekit({
                compilerOptions: {
                    // disable all warnings coming from src/lib/components/ui
                    warningFilter: (warning) => !warning.filename?.includes('src/lib/components/ui')
                },

                adapter: adapter({
                    // default options are shown. On some platforms
                    // these options are set automatically — see below
                    pages: 'build',
                    assets: 'build',
                    fallback: 'index.html',
                    precompress: false,
                    strict: true
                })
            })
        ],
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
            sourcemap: process.env.SOURCEMAP ? 'hidden' : false,
            rolldownOptions: {
                output: {
                    codeSplitting: {
                        groups: [
                            {
                                name: (moduleId) =>
                                    moduleId.includes(SVELTEKIT_RUNTIME)
                                        ? null
                                        : (VENDOR_CHUNKS.find(({ idPatterns }) =>
                                              idPatterns.some((pattern) =>
                                                  moduleId.includes(pattern)
                                              )
                                          )?.chunkName ?? null)
                            }
                        ]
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
