import { render, screen } from '@testing-library/svelte';
import { QueryClient } from '@tanstack/svelte-query';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { AnnotationView, VideoFrameView } from '#lib/api/lightly_studio_local/index.ts';
import { getFrameByIdOptions } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import type { SlotRegistry } from '#lib/extensions/index.ts';
import { registry } from '#lib/extensions/registry.ts';
import FakeSlotItem from '#lib/extensions/ExtensionSlot/FakeSlotItem.test.svelte';
import type { PageData, PageLoadEvent } from './$types';

const { queryClient } = vi.hoisted(() => ({ queryClient: { current: undefined as unknown } }));

vi.mock('@tanstack/svelte-query', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@tanstack/svelte-query')>()),
    useQueryClient: () => queryClient.current
}));
vi.mock('#lib/extensions/registry.ts', () => ({ registry: {} as SlotRegistry }));
vi.mock('$app/env/public', () => ({ PUBLIC_VIDEOS_FRAMES_MEDIA_URL: '/frames' }));
vi.mock('$app/navigation', () => ({ goto: vi.fn() }));
vi.mock('$app/state', () => ({
    page: { params: { dataset_id: 'dataset-1', collection_type: 'videos' } }
}));
vi.mock('#lib/hooks/index.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/hooks/index.ts')>()),
    useTrackSampleInspected: vi.fn()
}));
vi.mock('#lib/hooks/useFrame/useFrame.ts', () => ({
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
vi.mock('#lib/components/SampleDetails/SampleDetailsPanel.svelte', async () => ({
    default: (await import('./SampleDetailsPanelProbe.test.svelte')).default
}));

import { load } from './+page';
import FramePage from './+page.svelte';
import { probedCache } from './SampleDetailsPanelProbe.test.svelte';

// The page reads only these two fields of the load data.
const pageData = { collection_id: 'collection-1', sampleId: 'frame-1' } as PageData;
const annotations = [{ sample_id: 'annotation-1' }] as AnnotationView[];

describe('frame details page', () => {
    beforeEach(() => {
        delete registry['sample.details.side-panel'];
        const client = new QueryClient();
        queryClient.current = client;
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
    });

    it('gives the panel the annotations cache of the frame query', () => {
        render(FramePage, { props: { data: pageData } });

        expect(probedCache.current?.annotations()).toEqual(annotations);
    });

    it('renders the side panel slot with the frame id', () => {
        registry['sample.details.side-panel'] = [FakeSlotItem];
        render(FramePage, { props: { data: pageData } });

        expect(screen.getByTestId('fake-slot-item')).toHaveTextContent('frame-1');
    });

    it('renders nothing extra without a registered component', () => {
        render(FramePage, { props: { data: pageData } });

        expect(screen.queryByTestId('fake-slot-item')).not.toBeInTheDocument();
    });
});

describe('frame details page load', () => {
    it('passes the collection and the frame of the URL to the page', async () => {
        const params = { collection_id: 'collection-1', sample_id: 'frame-1' };

        await expect(load({ params } as PageLoadEvent)).resolves.toEqual({
            collection_id: 'collection-1',
            sampleId: 'frame-1'
        });
    });
});
