import { beforeEach, describe, it, expect, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { goto } from '$app/navigation';
import * as sdkModule from '#lib/api/lightly_studio_local/sdk.gen.ts';
import Page from './+page.svelte';
import { load } from './+page';
import type { PageData } from './$types';
import { flushSync } from 'svelte';
import type { SlotRegistry } from '#lib/extensions/index.ts';
import { registry } from '#lib/extensions/registry.ts';
import FakeSlotWrapper, {
    resetFakeSlotWrapper,
    setFakeSlotWrapper
} from '#lib/extensions/ExtensionSlot/FakeSlotWrapper.test.svelte';

let summaryData: { file_name: string; lidar_channels: []; camera_channels: [] } | undefined;
const adjacentSequences = vi.hoisted(() => ({
    data: undefined as
        | { previous_sample_id: string | null; next_sample_id: string | null }
        | undefined
}));

vi.mock('$app/navigation', () => ({ goto: vi.fn(), afterNavigate: vi.fn(), onNavigate: vi.fn() }));
vi.mock('#lib/extensions/registry.ts', () => ({ registry: {} as SlotRegistry }));

vi.mock('@tanstack/svelte-query', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@tanstack/svelte-query')>()),
    useQueryClient: () => ({ invalidateQueries: vi.fn() })
}));

vi.mock('#lib/components/PointCloudLabelingWorkspace/useStartSequenceTrack/index.ts', () => ({
    useStartSequenceTrack: () => ({ handleStartTrack: vi.fn() })
}));

vi.mock('#lib/components/PointCloudLabelingWorkspace/useExtendSequenceTrack/index.ts', () => ({
    useExtendSequenceTrack: () => ({ handleExtendTrack: vi.fn() })
}));

vi.mock('#lib/components/PointCloudLabelingWorkspace/useApplyTrackDimensions/index.ts', () => ({
    useApplyTrackDimensions: () => ({ handleApplyDimensions: vi.fn(), isApplying: () => false })
}));

vi.mock('#lib/components/PointCloudLabelingWorkspace/useDeleteSequenceTrack/index.ts', () => ({
    useDeleteSequenceTrack: () => ({ handleDeleteTrack: vi.fn() })
}));

vi.mock(
    '#lib/components/PointCloudLabelingWorkspace/FrameTimeline/useSequenceTracks.svelte.ts',
    () => ({
        useSequenceTracks: () => ({ query: { data: { tracks: [] } } })
    })
);

vi.mock(
    '#lib/components/PointCloudLabelingWorkspace/FrameTimeline/useSequenceTickTags.svelte.ts',
    () => ({
        useSequenceTickTags: () => ({ query: { data: { tags: [] } } })
    })
);

vi.mock('#lib/components/PointCloudLabelingWorkspace/EgoRange/useEgoPosition.svelte.ts', () => ({
    useEgoPosition: () => ({ query: { data: undefined } })
}));

vi.mock('$app/state', () => ({
    page: {
        url: new URL(
            'http://localhost/datasets/dataset-1/mcap/collection-1/mcap-sequences/sequence-1'
        ),
        params: { dataset_id: 'dataset-1' },
        data: { collection: { sample_type: 'sequence' } },
        state: {}
    },
    navigating: { type: null }
}));

vi.mock('#lib/hooks/useAdjacentMcapSequences/useAdjacentMcapSequences.ts', () => ({
    useAdjacentMcapSequences: () => ({ query: adjacentSequences })
}));

vi.mock('#lib/components/PointCloudLabelingWorkspace/useUpdateCuboidClass/index.ts', () => ({
    useUpdateCuboidClass: () => ({ handleLabelChange: vi.fn() })
}));

vi.mock(
    '#lib/components/PointCloudLabelingWorkspace/useCreateCuboidAnnotation/index.ts',
    async () => {
        const { writable } = await import('svelte/store');
        return {
            useCreateCuboidAnnotation: () => ({
                handleCreateCuboid: vi.fn(),
                showSelectClassDialog: writable(false),
                handleClassSelected: vi.fn(),
                handleClassDialogCancel: vi.fn(),
                getRememberedLabel: () => undefined,
                labels: { data: [] },
                tracks: { data: [] }
            })
        };
    }
);

vi.mock('#lib/hooks/index.ts', async () => {
    const { readonly, writable } = await import('svelte/store');
    const { useSettings } = await import('#lib/hooks/useSettings.ts');
    const { useEditLock } = await import('#lib/hooks/useEditLock/useEditLock.ts');
    const featureFlags = writable<string[]>([]);
    return {
        useSettings,
        useEditLock,
        useEndEditModeWhenLeavingUneditableSample: vi.fn(),
        useFeatureFlags: () => ({ featureFlags: readonly(featureFlags) }),
        useGlobalStorage: () => ({
            isEditingMode: writable(false),
            reversibleActions: writable([]),
            redoableActions: writable([]),
            filteredSampleCount: writable(0),
            lastAnnotationSource: writable({}),
            updateLastAnnotationSource: vi.fn(),
            removeLastAnnotationSource: vi.fn(),
            addReversibleAction: vi.fn()
        }),
        useAuth: () => ({ user: undefined }),
        useExportDialog: () => ({ openExportDialog: vi.fn() }),
        useOperatorsDialog: () => ({ openOperatorsDialog: vi.fn() }),
        usePostHog: () => ({ trackEvent: vi.fn() }),
        hasMinimumRole: () => true,
        useUpdateAnnotationsMutation: () => ({ updateAnnotations: vi.fn() }),
        useDeleteAnnotationWithUndo: () => ({ deleteWithUndo: vi.fn() }),
        useCanCreateAnnotationClass: () => true,
        // The workspace context fetches the sequence summary and tick details; stub them so no live query runs.
        useMcapSequenceSummary: () => ({
            summary: { data: summaryData, isLoading: false, isError: false },
            refetch: vi.fn()
        }),
        useMcapSequenceTicks: () => ({
            ticks: {
                data: {
                    ticks: [
                        { seq_number: 0, timestamp_ns: 1000 },
                        { seq_number: 1, timestamp_ns: 2000 }
                    ]
                }
            },
            refetch: vi.fn()
        }),
        useTickDetails: () => ({ tickDetails: { data: undefined } }),
        useCloudPointFrame: () => ({
            query: { data: undefined, isLoading: false, isError: false, refetch: vi.fn() }
        }),
        useTickCameraFrames: () => ({ query: { data: undefined } }),
        // The right panel shows the sequence tags once the summary loads; stub the tag hooks.
        useTags: () => ({ tags: writable([]), loadTags: vi.fn() }),
        useAddTagToSample: () => ({
            busy: writable(false),
            addExisting: vi.fn(),
            createAndAdd: vi.fn()
        }),
        useRemoveTagFromSample: () => ({ removeTagFromSample: vi.fn() }),
        useAnnotationCollections: () => ({ data: [] }),
        useMcapTickPrefetchScheduler: () => ({
            bufferedRanges: [],
            errors: new Map(),
            cancel: vi.fn()
        })
    };
});

const mockPageData = {
    datasetId: 'dataset-1',
    annotationSourceCollectionId: 'group-collection-1',
    collectionId: 'collection-1',
    collectionName: 'Collection 1',
    collectionType: 'mcap',
    sequenceId: 'sequence-1'
} as unknown as PageData;

describe('[collection_type]/[collection_id]/mcap-sequences/[sequence_id] page', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        summaryData = undefined;
        adjacentSequences.data = undefined;
        delete registry['sample.details.navigation'];
        resetFakeSlotWrapper();
    });

    it('renders the workspace', async () => {
        render(Page, { props: { data: mockPageData } });

        await waitFor(() =>
            expect(screen.getByTestId('point-cloud-labeling-workspace')).toBeInTheDocument()
        );
    });

    it('shows the recording file name in the breadcrumb once the summary loads', async () => {
        summaryData = { file_name: 'drive_001.mcap', lidar_channels: [], camera_channels: [] };
        render(Page, { props: { data: mockPageData } });

        const breadcrumb = await screen.findByTestId('workspace-breadcrumb');
        expect(breadcrumb).toHaveTextContent('drive_001.mcap');
    });

    it('falls back to the sequence id in the breadcrumb while the summary loads', async () => {
        render(Page, { props: { data: mockPageData } });

        const breadcrumb = await screen.findByTestId('workspace-breadcrumb');
        expect(breadcrumb).toHaveTextContent('Point cloud sequence-1');
    });

    it('reflects timeline navigation in the one-based tick hash', async () => {
        const user = userEvent.setup();
        render(Page, { props: { data: mockPageData } });

        await user.click(await screen.findByRole('button', { name: 'Next frame' }));

        expect(goto).toHaveBeenCalledOnce();
        const [url, options] = vi.mocked(goto).mock.calls[0];
        expect(url).toBeInstanceOf(URL);
        expect((url as URL).hash).toBe('#tick=2');
        expect(options).toMatchObject({ replace: true, reset: false });
    });

    it('opens the next sequence from the timeline on its first tick', async () => {
        adjacentSequences.data = { previous_sample_id: null, next_sample_id: 'sequence-2' };
        const user = userEvent.setup();
        render(Page, {
            props: { data: mockPageData }
        });

        expect(await screen.findByRole('button', { name: 'Previous sequence' })).toBeDisabled();
        await user.click(screen.getByRole('button', { name: 'Next sequence' }));

        expect(goto).toHaveBeenCalledExactlyOnceWith(
            '/datasets/dataset-1/mcap/collection-1/mcap-sequences/sequence-2'
        );
    });

    it('opens the previous sequence from the timeline', async () => {
        adjacentSequences.data = { previous_sample_id: 'sequence-0', next_sample_id: null };
        const user = userEvent.setup();
        render(Page, { props: { data: mockPageData } });

        expect(await screen.findByRole('button', { name: 'Next sequence' })).toBeDisabled();
        await user.click(screen.getByRole('button', { name: 'Previous sequence' }));

        expect(goto).toHaveBeenCalledExactlyOnceWith(
            '/datasets/dataset-1/mcap/collection-1/mcap-sequences/sequence-0'
        );
    });

    it('sends the timeline to the hrefs of a registered navigation component', async () => {
        registry['sample.details.navigation'] = FakeSlotWrapper;
        setFakeSlotWrapper({ hrefs: { previousHref: null, nextHref: '/first-next' } });
        adjacentSequences.data = { previous_sample_id: 'sequence-0', next_sample_id: 'sequence-2' };
        const user = userEvent.setup();
        render(Page, { props: { data: mockPageData } });
        const workspace = await screen.findByTestId('point-cloud-labeling-workspace');

        setFakeSlotWrapper({ hrefs: { previousHref: null, nextHref: '/second-next' } });
        flushSync();
        await user.click(screen.getByRole('button', { name: 'Next sequence' }));

        expect(goto).toHaveBeenCalledExactlyOnceWith('/second-next');
        expect(screen.getByRole('button', { name: 'Previous sequence' })).toBeDisabled();
        expect(screen.getByTestId('point-cloud-labeling-workspace')).toBe(workspace);
        expect(screen.getByTestId('fake-slot-wrapper')).toHaveAttribute(
            'data-target-href',
            '/datasets/dataset-1/mcap/collection-1/mcap-sequences/target-sample'
        );
    });
});

describe('point-cloud sequence page load', () => {
    // The route dataset slot carries a collection id; the dataset id comes from the loaded collection.
    const loadWith = (search: string, parentData: unknown): ReturnType<typeof load> =>
        load({
            params: {
                dataset_id: 'root-collection',
                collection_type: 'group',
                collection_id: 'group-collection',
                sequence_id: 'sequence'
            },
            url: new URL(
                `http://localhost/datasets/root-collection/group/group-collection/mcap-sequences/sequence${search}`
            ),
            parent: async () => parentData
        } as unknown as Parameters<typeof load>[0]);

    it('uses the MCAP group collection for sources and keeps the sequence breadcrumb', async () => {
        const result = await loadWith('?group_id=group', {
            collection: {
                dataset_id: 'dataset',
                collection_id: 'sequence-collection',
                name: 'Sequences',
                sample_type: 'sequence',
                parent_collection_id: 'root-collection'
            },
            collectionHierarchy: [
                {
                    collection_id: 'group-collection',
                    name: 'Sequences_groups',
                    sample_type: 'group'
                }
            ]
        });

        expect(result).toEqual({
            datasetId: 'dataset',
            annotationSourceCollectionId: 'group-collection',
            collectionName: 'Sequences',
            collectionType: 'sequence',
            collectionId: 'sequence-collection',
            sequenceId: 'sequence',
            groupId: 'group'
        });
    });

    it('uses the current group collection for sources and breadcrumbs its sequence parent', async () => {
        const result = await loadWith('', {
            collection: {
                dataset_id: 'dataset',
                collection_id: 'group-collection',
                name: 'Group',
                sample_type: 'group',
                parent_collection_id: 'sequence-collection'
            },
            collectionHierarchy: [
                { collection_id: 'sequence-collection', name: 'Sequences', sample_type: 'sequence' }
            ]
        });

        expect(result).toEqual({
            datasetId: 'dataset',
            annotationSourceCollectionId: 'group-collection',
            collectionName: 'Sequences',
            collectionType: 'sequence',
            collectionId: 'sequence-collection',
            sequenceId: 'sequence',
            groupId: undefined
        });
    });

    it('loads the hierarchy to find the MCAP group when the sequence collection is the root', async () => {
        const collection = {
            dataset_id: 'dataset',
            collection_id: 'sequence-collection',
            name: 'Sequences',
            sample_type: 'sequence',
            parent_collection_id: null
        };
        const groupCollection = { collection_id: 'group-collection', sample_type: 'group' };
        const readCollectionHierarchy = vi
            .spyOn(sdkModule, 'readCollectionHierarchy')
            .mockResolvedValue({
                data: [collection, groupCollection]
            } as unknown as Awaited<ReturnType<typeof sdkModule.readCollectionHierarchy>>);

        const result = await loadWith('', { collection, collectionHierarchy: [] });

        expect(readCollectionHierarchy).toHaveBeenCalledExactlyOnceWith(
            expect.objectContaining({ path: { collection_id: 'sequence-collection' } })
        );
        expect(result).toMatchObject({
            annotationSourceCollectionId: 'group-collection',
            collectionId: 'sequence-collection'
        });
    });
});
