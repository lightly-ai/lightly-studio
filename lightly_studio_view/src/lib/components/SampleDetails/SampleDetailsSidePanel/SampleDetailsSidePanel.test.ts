import { render, screen } from '@testing-library/svelte';
import { describe, expect, it, vi } from 'vitest';
import type { SlotRegistry } from '$lib/extensions';
import { registry } from '$lib/extensions/registry';
import FakeSlotItem from '$lib/extensions/ExtensionSlot/FakeSlotItem.test.svelte';
import SampleDetailsSidePanel from './SampleDetailsSidePanel.svelte';

vi.mock('$lib/extensions/registry', () => ({ registry: {} as SlotRegistry }));
vi.mock('$lib/contexts/SampleDetailsAnnotation.svelte', () => ({
    useAnnotationLabelContext: () => ({ context: {} })
}));
vi.mock('$lib/components', async () => {
    const stub = (await import('../SampleDetailsPanel.stub.svelte')).default;
    return { Card: stub, CardContent: stub };
});
vi.mock('$lib/components/SegmentTags/SegmentTags.svelte', async () => ({
    default: (await import('../SampleDetailsPanel.stub.svelte')).default
}));
vi.mock('../SampleDetailsAnnotationSegment/SampleDetailsAnnotationSegment.svelte', async () => ({
    default: (await import('../SampleDetailsPanel.stub.svelte')).default
}));
vi.mock(
    '../SampleDetailsClassificationSegment/SampleDetailsClassificationSegment.svelte',
    async () => ({ default: (await import('../SampleDetailsPanel.stub.svelte')).default })
);
vi.mock('../SampleDetailsCaptionsSegment/SampleDetailsCaptionSegment.svelte', async () => ({
    default: (await import('../SampleDetailsPanel.stub.svelte')).default
}));

describe('SampleDetailsSidePanel', () => {
    it('renders the components registered in the side panel slot', () => {
        registry['sample.details.side-panel'] = [FakeSlotItem];
        render(SampleDetailsSidePanel, {
            props: {
                sample: { sample_id: 'sample-1' },
                onUpdate: vi.fn(),
                annotationsIdsToHide: new Set<string>(),
                collectionId: 'collection-1',
                isPanModeEnabled: false
            }
        });

        expect(screen.getByTestId('fake-slot-item')).toHaveTextContent('sample-1');
    });
});
