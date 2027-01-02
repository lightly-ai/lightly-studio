import { render, screen } from '@testing-library/svelte';
import { createRawSnippet } from 'svelte';
import { describe, expect, it, vi } from 'vitest';
import SampleDetailsSidePanel from './SampleDetailsSidePanel.svelte';
vi.mock('#lib/contexts/SampleDetailsAnnotation.svelte.ts', () => ({
    useAnnotationLabelContext: () => ({ context: {} })
}));
vi.mock('#lib/components/index.ts', async () => {
    const stub = (await import('../SampleDetailsPanelStub.test.svelte')).default;
    return { Card: stub, CardContent: stub };
});
vi.mock('#lib/components/SegmentTags/SegmentTags.svelte', async () => ({
    default: (await import('../SampleDetailsPanelStub.test.svelte')).default
}));
vi.mock('../SampleDetailsAnnotationSegment/SampleDetailsAnnotationSegment.svelte', async () => ({
    default: (await import('../SampleDetailsPanelStub.test.svelte')).default
}));
vi.mock(
    '../SampleDetailsClassificationSegment/SampleDetailsClassificationSegment.svelte',
    async () => ({ default: (await import('../SampleDetailsPanelStub.test.svelte')).default })
);
vi.mock('../SampleDetailsCaptionsSegment/SampleDetailsCaptionSegment.svelte', async () => ({
    default: (await import('../SampleDetailsPanelStub.test.svelte')).default
}));

describe('SampleDetailsSidePanel', () => {
    it('renders the header at the top of the panel', () => {
        render(SampleDetailsSidePanel, {
            props: {
                sample: { sample_id: 'sample-1' },
                onUpdate: vi.fn(),
                annotationsIdsToHide: new Set<string>(),
                collectionId: 'collection-1',
                isPanModeEnabled: false,
                header: createRawSnippet(() => ({
                    render: () => '<span data-testid="side-panel-header">Header</span>'
                }))
            }
        });

        expect(screen.getByTestId('side-panel-header')).toBeInTheDocument();
    });
});
