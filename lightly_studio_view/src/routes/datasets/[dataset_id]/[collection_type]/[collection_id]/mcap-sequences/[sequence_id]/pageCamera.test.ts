import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import { get } from 'svelte/store';
import { goto, onNavigate } from '$app/navigation';
import { TEST_EDIT_LOCK_HOLDER } from '#lib/hooks/useEditLock/editLockHolder.testHelpers.ts';
import { useEditLock } from '#lib/hooks/useEditLock/useEditLock.ts';
import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
import Page from './+page.svelte';
import type { PageData } from './$types';

vi.mock('$app/navigation', () => ({ goto: vi.fn(), afterNavigate: vi.fn(), onNavigate: vi.fn() }));
vi.mock('$app/state', () => ({
    page: {
        url: new URL('http://localhost/datasets/d/mcap/c/mcap-sequences/s#tick=2&camera=CAM_A'),
        params: { dataset_id: 'dataset-1' },
        state: {}
    },
    navigating: { type: null }
}));
vi.mock('#lib/hooks/index.ts', async () => ({
    ...(await import('#lib/hooks/useEndEditModeOnLeave/useEndEditModeOnLeave.ts')),
    useMcapSequenceSummary: () => ({ summary: { data: undefined } })
}));
vi.mock('#lib/hooks/useAdjacentMcapSequences/useAdjacentMcapSequences.ts', () => ({
    useAdjacentMcapSequences: () => ({ query: { data: undefined } })
}));
vi.mock(
    '#lib/components/PointCloudLabelingWorkspace/PointCloudLabelingWorkspace.svelte',
    async () => ({
        default: (await import('./WorkspaceStub.test.svelte')).default
    })
);

const data = {
    datasetId: 'dataset-1',
    annotationSourceCollectionId: 'group-1',
    collectionId: 'collection-1',
    collectionName: 'Collection 1',
    collectionType: 'mcap',
    sequenceId: 'sequence-1'
} as unknown as PageData;

describe('point-cloud sequence page hash state', () => {
    afterEach(() => vi.clearAllMocks());

    it('gives the tick and camera of the hash to the workspace and writes its changes', async () => {
        render(Page, { props: { data } });
        const hashState = screen.getByTestId('workspace-hash-state');
        expect(hashState).toHaveTextContent('tick 2, camera CAM_A');

        await fireEvent.click(screen.getByRole('button', { name: 'Go to tick 5' }));
        await fireEvent.click(screen.getByRole('button', { name: 'Open CAM_B' }));

        expect(hashState).toHaveTextContent('tick 5, camera CAM_B');
        const writtenHashes = vi.mocked(goto).mock.calls.map(([url]) => (url as URL).hash);
        expect(writtenHashes).toEqual(['#tick=5&camera=CAM_A', '#tick=5&camera=CAM_B']);
    });
});

describe('point-cloud sequence page edit mode', () => {
    it('ends edit mode when a locked sequence is left for the grid', () => {
        const { setEditLock } = useEditLock();
        const { isEditingMode, setIsEditingMode } = useGlobalStorage();
        setEditLock('open', TEST_EDIT_LOCK_HOLDER);
        setIsEditingMode(true);
        render(Page, { props: { data } });
        setEditLock('locked', TEST_EDIT_LOCK_HOLDER);

        const [endEditMode] = vi.mocked(onNavigate).mock.calls[0];
        endEditMode({
            from: { route: { id: '/mcap-sequences/[sequence_id]' } },
            to: { route: { id: '/mcap-sequences' } }
        } as unknown as Parameters<typeof endEditMode>[0]);

        setEditLock('open', TEST_EDIT_LOCK_HOLDER);
        expect(get(isEditingMode)).toBe(false);
    });
});
