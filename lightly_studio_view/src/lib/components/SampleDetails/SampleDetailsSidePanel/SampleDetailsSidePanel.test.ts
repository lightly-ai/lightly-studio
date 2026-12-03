import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/svelte';
import { useGlobalStorage } from '$lib/hooks/useGlobalStorage';
import SampleDetailsSidePanel from './SampleDetailsSidePanel.svelte';

vi.mock('./SampleDetailsSidePanelDetails/SampleDetailsSidePanelDetails.svelte', async () => ({
    default: (
        await import('./SampleDetailsSidePanelDetails/SampleDetailsSidePanelDetails.stub.svelte')
    ).default
}));
const changeLog = vi.hoisted(() => ({ data: [] as unknown[] }));
vi.mock('$lib/hooks', async (importOriginal) => ({
    ...(await importOriginal<typeof import('$lib/hooks')>()),
    useSampleChangeLog: () => ({
        query: { data: changeLog.data, isPending: false, refetch: vi.fn() }
    })
}));

const { sampleDetailsSidePanelTab } = useGlobalStorage();

const defaultProps = {
    sample: { sample_id: 's1', annotations: [], captions: [], tags: [] },
    onUpdate: vi.fn(),
    annotationsIdsToHide: new Set<string>(),
    collectionId: 'c1',
    isPanModeEnabled: false
};

describe('SampleDetailsSidePanel', () => {
    beforeEach(() => {
        sampleDetailsSidePanelTab.set('details');
        changeLog.data = [];
    });

    it('keeps the Details content mounted while History shows', () => {
        sampleDetailsSidePanelTab.set('history');
        render(SampleDetailsSidePanel, { props: defaultProps });

        expect(screen.getByTestId('sample-details-side-panel-details')).toBeInTheDocument();
        expect(screen.getByTestId('sample-history-panel')).toBeInTheDocument();
    });
});
