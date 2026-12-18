import { render, screen } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { SlotRegistry } from '$lib/extensions';
import { registry } from '$lib/extensions/registry';
import FakeSlotItem from '$lib/extensions/ExtensionSlot/FakeSlotItem.test.svelte';
import Page from './+page.svelte';
import type { PageData } from './$types';

vi.mock('$lib/extensions/registry', () => ({ registry: {} as SlotRegistry }));
vi.mock('$app/navigation', () => ({ goto: vi.fn() }));
vi.mock('$app/state', () => ({
    page: { params: { dataset_id: 'dataset-1', collection_type: 'video_frames' } }
}));
vi.mock('$lib/components/SampleDetails/SampleDetailsPanel.svelte', async () => ({
    default: (await import('$lib/components/SampleDetails/ImageDetailsPanel.stub.svelte')).default
}));
vi.mock('$lib/components/FrameDetailsBreadcrumb/FrameDetailsBreadcrumb.svelte', async () => ({
    default: (await import('$lib/components/SampleDetails/SampleDetailsPanel.stub.svelte')).default
}));
vi.mock('$lib/components/FrameDetailsNavigation/FrameDetailsNavigation.svelte', async () => ({
    default: (await import('$lib/components/SampleDetails/SampleDetailsPanel.stub.svelte')).default
}));
vi.mock('$lib/hooks/useFrame/useFrame', () => ({
    useFrame: () => ({
        refetch: vi.fn(),
        videoFrame: {
            data: {
                sample_id: 'loaded-frame-1',
                sample: { sample_id: 'loaded-frame-1' },
                video: { width: 1, height: 1 }
            }
        }
    })
}));
vi.mock('$lib/hooks', () => ({ useTrackSampleInspected: vi.fn() }));
vi.mock('./toFrameDetailsSample', () => ({ toFrameDetailsSample: () => ({}) }));

// The page reads only these two fields of the load data.
const pageData = { collection_id: 'collection-1', sampleId: 'frame-1' } as PageData;

describe('frame page side panel slot', () => {
    beforeEach(() => {
        delete registry['sample.details.side-panel'];
    });

    it('renders the side panel slot with the frame id', () => {
        registry['sample.details.side-panel'] = [FakeSlotItem];
        render(Page, { props: { data: pageData } });

        expect(screen.getByTestId('fake-slot-item')).toHaveTextContent('frame-1');
    });

    it('renders nothing extra without a registered component', () => {
        render(Page, { props: { data: pageData } });

        expect(screen.queryByTestId('fake-slot-item')).not.toBeInTheDocument();
    });
});
