import { render } from '@testing-library/svelte';
import { QueryClient } from '@tanstack/svelte-query';
import { describe, expect, it, vi } from 'vitest';
import type { AnnotationView, VideoFrameView } from '$lib/api/lightly_studio_local';
import { getFrameByIdOptions } from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
import type { PageData } from './$types';

const { queryClient } = vi.hoisted(() => ({ queryClient: { current: undefined as unknown } }));

vi.mock('@tanstack/svelte-query', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@tanstack/svelte-query')>()),
    useQueryClient: () => queryClient.current
}));
vi.mock('$env/static/public', () => ({ PUBLIC_VIDEOS_FRAMES_MEDIA_URL: '/frames' }));
vi.mock('$app/navigation', () => ({ goto: vi.fn() }));
vi.mock('$app/state', () => ({
    page: { params: { dataset_id: 'dataset-1', collection_type: 'videos' } }
}));
vi.mock('$lib/hooks', async (importOriginal) => ({
    ...(await importOriginal<typeof import('$lib/hooks')>()),
    useTrackSampleInspected: vi.fn()
}));
vi.mock('$lib/hooks/useFrame/useFrame', () => ({
    useFrame: (getSampleId: () => string) => ({
        refetch: vi.fn(),
        videoFrame: {
            get data() {
                return (queryClient.current as QueryClient).getQueryData(
                    getFrameByIdOptions({ path: { sample_id: getSampleId() } }).queryKey
                );
            }
        }
    })
}));
vi.mock('$lib/components/SampleDetails/SampleDetailsPanel.svelte', async () => ({
    default: (await import('./SampleDetailsPanelProbe.test.svelte')).default
}));

import FramePage from './+page.svelte';
import { probedCache } from './SampleDetailsPanelProbe.test.svelte';

describe('frame details page', () => {
    it('gives the panel the annotations cache of the frame query', () => {
        const client = new QueryClient();
        queryClient.current = client;
        const annotations = [{ sample_id: 'annotation-1' }] as AnnotationView[];
        const frame = {
            sample: { sample_id: 'frame-1', annotations },
            width: 10,
            height: 10,
            video: { width: 10, height: 10 }
        } as unknown as VideoFrameView;
        client.setQueryData(
            getFrameByIdOptions({ path: { sample_id: 'frame-1' } }).queryKey,
            frame
        );

        render(FramePage, {
            props: { data: { collection_id: 'collection-1', sampleId: 'frame-1' } as PageData }
        });

        expect(probedCache.current?.annotations()).toEqual(annotations);
    });
});
