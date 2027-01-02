import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/svelte';
import { fromStore, writable, type Writable } from 'svelte/store';
import * as appState from '$app/state';
import { tick } from 'svelte';
import '@testing-library/jest-dom';

import { APP_ROUTES } from '#lib/routes.ts';
import type { PanelType } from '#lib/hooks/useGlobalStorage.ts';
import {
    setAnnotationSourceDataset,
    useImageAnnotationCounts,
    useImageAnnotationCountsBySampleTags,
    useMcapSequenceAnnotationCounts,
    useMcapSequenceFilters,
    useMetadataDistributionsBySampleTags
} from '#lib/hooks/index.ts';
import { useAnnotationCollectionsFilter } from '#lib/hooks/useAnnotationCollectionsFilter/useAnnotationCollectionsFilter.ts';
import { useAnnotationsFilter } from '#lib/hooks/useAnnotationsFilter/useAnnotationsFilter.ts';
import { EMPTY_PLOT_SELECTION } from '#lib/hooks/useEmbeddingFilter/useEmbeddingPlotSelection.ts';
import { useImageFilters } from '#lib/hooks/useImageFilters/useImageFilters.ts';
import { useVideoFrameAnnotationCounts } from '#lib/hooks/useVideoFrameAnnotationsCount/useVideoFrameAnnotationsCount.js';
import { useVideoFilters } from '#lib/hooks/useVideoFilters/useVideoFilters.ts';
import { useSelectAll } from '#lib/hooks/useSelectAll/useSelectAll.ts';
import { SampleType } from '#lib/api/lightly_studio_local/index.ts';
import type { SlotRegistry } from '#lib/extensions/index.ts';
import FakeNamedFilter from '#lib/extensions/NamedFiltersSlot/FakeNamedFilter.test.svelte';
import { registry } from '#lib/extensions/registry.ts';
import type { LayoutLoadResult } from './+layout';
import LayoutWorkspaceTestWrapper from './LayoutWorkspaceTestWrapper.test.svelte';

// Tests that need the window listeners of the layout set `isBrowser` to true.
const environment = vi.hoisted(() => ({ isBrowser: false }));
vi.mock('$app/env', () => ({
    get browser() {
        return environment.isBrowser;
    }
}));
vi.mock('$app/navigation', () => ({ afterNavigate: vi.fn() }));

vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', () => ({
    readAnnotationEmbedding: vi.fn(),
    getFeatures: vi.fn().mockResolvedValue({ data: [] })
}));
vi.mock('#lib/workers/maskRendererPool.ts', () => ({
    shutdownMaskRendererPool: vi.fn()
}));
vi.mock('#lib/hooks/useEmbeddingFilter/useEmbeddingFilterForAnnotations.ts', () => ({
    clearAnnotationPlotSelection: vi.fn()
}));
vi.mock('./imageAnnotationCountsFilter', () => ({
    buildImageAnnotationCountsFilter: vi.fn(() => ({}))
}));
vi.mock('./videoAnnotationCountsFilter', () => ({
    buildVideoAnnotationCountsFilter: vi.fn(() => ({}))
}));
vi.mock('#lib/utils/buildAnnotationCountsFilters.ts', () => ({
    buildVideoFrameAnnotationCountsFilter: vi.fn(() => ({}))
}));
vi.mock('#lib/components/GridItem/index.ts', () => ({
    GRID_IMAGE_SEARCH_DROP_EVENT: 'grid-image-search-drop'
}));

vi.mock('paneforge', async () => {
    const { default: Stub } = await import('./LayoutStub.test.svelte');
    return { PaneGroup: Stub, Pane: Stub, PaneResizer: Stub };
});
vi.mock('#lib/components/index.ts', async () => {
    const { default: Stub } = await import('./LayoutStub.test.svelte');
    // The footer text is asserted in the tests, so it renders for real.
    const { default: Footer } = await import('#lib/components/Footer/Footer.svelte');
    // The filter panel buttons render inside the title bar, so it renders for real.
    const { default: PanelTitleBar } =
        await import('#lib/components/PanelTitleBar/PanelTitleBar.svelte');
    return {
        Button: Stub,
        CombinedMetadataDimensionsFilters: Stub,
        DatasetGridHeader: Stub,
        Footer,
        LabelsMenu: Stub,
        Onboarding: Stub,
        PanelTitleBar,
        SelectionPill: Stub,
        ShowFiltersButton: Stub,
        TagsMenu: Stub,
        SidePanelTabs: Stub,
        Header: (await import('./LayoutHeaderStub.test.svelte')).default,
        Separator: Stub
    };
});
vi.mock('#lib/components/ui/tooltip/index.ts', async () => {
    const { default: Stub } = await import('./LayoutStub.test.svelte');
    return { Tooltip: Stub };
});
vi.mock('#lib/components/ui/separator/separator.svelte', async () => ({
    default: (await import('./LayoutStub.test.svelte')).default
}));
vi.mock('#lib/components/QueryEditorPanel/QueryEditorPanel.svelte', async () => ({
    default: (await import('./LayoutStub.test.svelte')).default
}));
vi.mock('#lib/components/Header/MenuDialogHost.svelte', async () => ({
    default: (await import('./LayoutStub.test.svelte')).default
}));
vi.mock('#lib/components/QueryControl/QueryControl.svelte', async () => ({
    default: (await import('./LayoutStub.test.svelte')).default
}));
vi.mock('#lib/components/AnnotationCollectionsMenu/AnnotationCollectionsMenu.svelte', async () => ({
    default: (await import('./LayoutStub.test.svelte')).default
}));
vi.mock(
    '#lib/components/EmbeddingSelectionFilterItem/EmbeddingSelectionFilterItem.svelte',
    async () => ({ default: (await import('./LayoutStub.test.svelte')).default })
);
vi.mock('#lib/components/ClearAllFiltersButton/index.ts', async () => ({
    default: (await import('./LayoutStub.test.svelte')).default
}));
vi.mock('#lib/extensions/registry.ts', () => ({ registry: {} as SlotRegistry }));
vi.mock('#lib/components/ConfusionCellFilterItem/index.ts', async () => ({
    default: (await import('./LayoutStub.test.svelte')).default
}));
vi.mock('#lib/components/DatasetDistributionPanel/DatasetDistributionPanel.svelte', async () => ({
    default: (await import('./DistributionPanelStub.test.svelte')).default
}));

vi.mock('#lib/hooks/useGlobalStorage.ts');
vi.mock('#lib/hooks/useHideAnnotations.ts', () => ({
    useHideAnnotations: vi.fn(() => ({ handleKeyEvent: vi.fn() }))
}));
vi.mock('#lib/hooks/useHasEmbeddings/useHasEmbeddings.ts', () => ({
    useHasEmbeddings: vi.fn(() => ({ data: undefined }))
}));
vi.mock('#lib/hooks/useAnnotationLabels/useAnnotationLabels.ts', () => ({
    useAnnotationLabels: vi.fn(() => ({ data: undefined }))
}));
vi.mock('#lib/hooks/useAnnotationsFilter/useAnnotationsFilter.ts', () => ({
    useAnnotationsFilter: vi.fn(() => ({
        annotationFilter: writable(null),
        annotationFilterRows: [],
        toggleAnnotationFilterSelection: vi.fn(),
        setAnnotationCounts: vi.fn(),
        setUnannotatedSampleCount: vi.fn(),
        includeUnannotatedSamples: writable(false),
        pruneInvalidSelections: vi.fn()
    }))
}));
vi.mock('#lib/hooks/useDimensions/useDimensions.ts', () => ({
    useDimensions: vi.fn(() => ({ dimensionsValues: writable({}) }))
}));
vi.mock('#lib/hooks/useVideoAnnotationsCount/useVideoAnnotationsCount.js', () => ({
    useVideoAnnotationCounts: vi.fn(() => ({ data: undefined }))
}));
vi.mock('#lib/hooks/useMetadataFilters/useMetadataFilters.js', () => ({
    useMetadataFilters: vi.fn(() => ({
        metadataValues: writable({}),
        metadataBounds: writable({}),
        metadataInfo: writable([
            { name: 'city', type: 'string' },
            { name: 'score', type: 'float' }
        ]),
        categoricalMetadataValues: writable({}),
        updateMetadataValues: vi.fn()
    })),
    createMetadataFilters: vi.fn(() => undefined)
}));
vi.mock('#lib/hooks/useVideoFrameAnnotationsCount/useVideoFrameAnnotationsCount.js', () => ({
    useVideoFrameAnnotationCounts: vi.fn(() => ({ data: undefined }))
}));
vi.mock('#lib/hooks/useVideoFramesBounds/useVideoFramesBounds.js', () => ({
    useVideoFramesBounds: vi.fn(() => ({ videoFramesBoundsValues: writable({}) }))
}));
vi.mock('#lib/hooks/useVideosBounds/useVideosBounds.js', () => ({
    useVideoBounds: vi.fn(() => ({ videoBoundsValues: writable({}) }))
}));
vi.mock('#lib/hooks/useImageFilters/useImageFilters.ts', () => ({
    useImageFilters: vi.fn(() => ({
        imageFilter: writable(null),
        filterParams: writable(null),
        imageQueryExpression: writable(null),
        imageSortBy: writable(null),
        updateQueryExpr: vi.fn()
    }))
}));
vi.mock('#lib/hooks/useVideoFilters/useVideoFilters.ts', () => ({
    useVideoFilters: vi.fn(() => ({
        videoFilter: writable(null),
        filterParams: writable(null),
        videoQueryExpression: writable(null),
        videoSortBy: writable(null),
        updateQueryExpr: vi.fn()
    })),
    buildVideoFilter: vi.fn(() => null)
}));
vi.mock('#lib/hooks/useAnnotationCollectionsFilter/useAnnotationCollectionsFilter.ts', () => ({
    useAnnotationCollectionsFilter: vi.fn(() => ({
        selectedCollectionIds: writable([]),
        allSourcesHidden: writable(false)
    }))
}));
// The panels also import these hooks through the barrel, so reuse their mocks from above.
vi.mock('#lib/hooks/index.ts', async () => ({
    ...(await import('#lib/hooks/useSubmitCombinationSelection/buildSamplingRequest.ts')),
    ...(await import('#lib/hooks/useStrategyBuilder/index.ts')),
    ...(await import('#lib/hooks/useAnnotationLabels/useAnnotationLabels.ts')),
    ...(await import('#lib/hooks/useGlobalStorage.ts')),
    ...(await import('#lib/hooks/useMetadataFilters/useMetadataFilters.js')),
    ...(await import('#lib/hooks/useVideoFilters/useVideoFilters.ts')),
    ...(await import('#lib/hooks/useAnnotationCollectionsFilter/useAnnotationCollectionsFilter.ts')),
    ...(await import('#lib/hooks/useVideoAnnotationsCount/useVideoAnnotationsCount.js')),
    ...(await import('#lib/hooks/useMcapSequenceFilters/useMcapSequenceFilters.ts')),
    useNamedFilters: vi.fn(() => ({ namedFilters: writable({}), setNamedFilter: vi.fn() })),
    useSelectionSummary: vi.fn(() => ({
        selectedCount: writable(0),
        clearSelection: vi.fn()
    })),
    useAnnotationCollections: vi.fn(() => ({ data: [] })),
    useImageAnnotationCounts: vi.fn(() => ({ data: undefined })),
    useMcapSequenceAnnotationCounts: vi.fn(() => ({ data: undefined })),
    useImageAnnotationCountsQueryKey: ['imageAnnotationCounts'],
    useNumericMetadataDistribution: vi.fn(() => ({
        data: { score: { binEdges: [0, 1], counts: [1] } }
    })),
    useImageFieldDistribution: vi.fn(() => ({ data: undefined, isFetching: false })),
    useCategoricalMetadataDistribution: vi.fn(() => ({
        data: undefined,
        isFetching: false,
        error: null,
        refetch: vi.fn()
    })),
    usePostHog: vi.fn(() => ({ trackEvent: vi.fn() })),
    useFeatureFlags: vi.fn(() => ({ featureFlags: writable([]), ready: Promise.resolve() })),
    useInvalidateAnnotationGridQueries: () => vi.fn(),
    useTrackSampleInspected: vi.fn(),
    useSeedAnnotationSourceFilter: vi.fn(),
    setAnnotationClasses: vi.fn(),
    setAnnotationSourceDataset: vi.fn(),
    useUnannotatedSampleCount: vi.fn(() => ({ data: undefined })),
    useUnannotatedSamplesFilter: vi.fn(() => ({ scopeToCollection: vi.fn() })),
    useImageAnnotationCountsBySampleTags: vi.fn(() => ({
        data: undefined,
        isFetching: false,
        error: null
    })),
    useMetadataDistributionsBySampleTags: vi.fn(() => ({ data: undefined })),
    useTags: vi.fn(() => ({
        tags: writable([{ tag_id: 'tag-a', name: 'Reviewed' }]),
        isLoading: writable(false),
        error: writable(null),
        loadTags: vi.fn(),
        tagsSelected: writable(new Set())
    })),
    useOnboarding: vi.fn(() => ({
        state: writable('unseen'),
        invite: vi.fn(() => false),
        start: vi.fn(),
        openingSample: vi.fn(),
        dismiss: vi.fn(),
        complete: vi.fn(),
        replay: vi.fn(),
        requestReplay: vi.fn(),
        replayRequested: writable(0),
        registerOpenFirstSampleHandler: vi.fn(() => vi.fn()),
        dispatchOpenFirstSample: vi.fn(),
        registerOpeningSampleHandler: vi.fn(() => vi.fn()),
        dispatchOpeningSample: vi.fn()
    })),
    TOUR_VERSION: 1
}));
vi.mock('#lib/components/Onboarding/Onboarding.svelte', async () => ({
    default: (await import('./LayoutStub.test.svelte')).default
}));
vi.mock('#lib/hooks/useSelectAll/useSelectAll.ts', () => ({
    useSelectAll: vi.fn(() => ({ handleSelectAll: vi.fn() }))
}));
vi.mock('#lib/hooks/useSearchEmbedding/useSearchEmbedding.ts', () => ({
    useSearchEmbedding: vi.fn(() => ({
        image: writable(null),
        isPending: writable(false),
        setText: vi.fn(),
        setImage: vi.fn(),
        setEmbedding: vi.fn(),
        clear: vi.fn(),
        onError: vi.fn()
    }))
}));
vi.mock('#lib/hooks/useEvaluationRuns/useEvaluationRuns.ts', () => ({
    useEvaluationRuns: vi.fn(() => ({ data: undefined, isLoading: false, error: null }))
}));

import * as useGlobalStorageModule from '#lib/hooks/useGlobalStorage.ts';
import * as useHasEmbeddingsModule from '#lib/hooks/useHasEmbeddings/useHasEmbeddings.ts';

let mockActivePanel: ReturnType<typeof writable<PanelType>>;
let mockFilterPanelCollapsed: ReturnType<typeof writable<boolean>>;
let mockFilteredCaptionCount: ReturnType<typeof writable<number>>;

function setPageRoute(routeId: string | null): void {
    vi.spyOn(appState, 'page', 'get').mockReturnValue({
        route: { id: routeId },
        params: {
            dataset_id: 'test-dataset-id',
            collection_id: 'test-collection-id',
            collection_type: 'image'
        }
    } as unknown as typeof appState.page);
}

beforeEach(() => {
    vi.clearAllMocks();
    environment.isBrowser = false;
    delete registry['grid.filter-panel'];

    mockActivePanel = writable<PanelType>('none');
    mockFilterPanelCollapsed = writable(false);
    mockFilteredCaptionCount = writable(0);

    vi.mocked(useGlobalStorageModule.useGlobalStorage).mockReturnValue({
        activePanel: mockActivePanel,
        setActivePanel: vi.fn(),
        filterPanelCollapsed: mockFilterPanelCollapsed,
        toggleFilterPanelCollapsed: vi.fn(),
        filteredSampleCount: writable(0),
        filteredCaptionCount: mockFilteredCaptionCount,
        filteredAnnotationCount: writable(0),
        textEmbedding: writable(undefined),
        collections: writable({}),
        retrieveParentCollection: vi.fn(() => null)
    } as Partial<ReturnType<typeof useGlobalStorageModule.useGlobalStorage>> as ReturnType<
        typeof useGlobalStorageModule.useGlobalStorage
    >);

    vi.mocked(useHasEmbeddingsModule.useHasEmbeddings).mockReturnValue({
        data: undefined
    } as Partial<ReturnType<typeof useHasEmbeddingsModule.useHasEmbeddings>> as ReturnType<
        typeof useHasEmbeddingsModule.useHasEmbeddings
    >);
});

describe('distribution comparison query selection', () => {
    it('enables only the active class or metadata comparison', async () => {
        const select = async (testId: string) => {
            await screen.getByTestId(testId).click();
            // Flush the panel selection before reading reactive query parameters.
            await tick();
        };
        setPageRoute(APP_ROUTES.images);
        mockActivePanel.set('distribution');

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        await screen.findByTestId('distribution-select-tag');
        await select('distribution-select-tag');

        await select('distribution-select-classes-all');
        expect(screen.getByText('Annotation classes')).toBeInTheDocument();
        expect(
            vi
                .mocked(useImageAnnotationCountsBySampleTags)
                .mock.calls.map(([params]) => params().enabled)
        ).toEqual([true, false, false, false]);

        for (const [field, type] of [
            ['city', 'categorical'],
            ['score', 'numeric']
        ] as const) {
            await select(`distribution-select-metadata-${field}`);
            expect(
                vi.mocked(useMetadataDistributionsBySampleTags).mock.calls[0][0]()
            ).toMatchObject({
                field: { name: field, type },
                enabled: true
            });
        }

        await select('distribution-select-metadata-undefined');
        expect(vi.mocked(useMetadataDistributionsBySampleTags).mock.calls[0][0]()).toMatchObject({
            field: undefined
        });
    });
});

describe('video distribution panel', () => {
    it('opens the video panel on the videos route', async () => {
        setPageRoute(APP_ROUTES.videos);
        mockActivePanel.set('distribution');

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });

        expect(await screen.findByText('Annotation classes')).toBeInTheDocument();
    });
});

describe('distribution plot selection', () => {
    // Opening a sample unmounts the panel like closing it does, so a reopen covers both.
    it.each([APP_ROUTES.images, APP_ROUTES.videos])(
        'keeps the picked plot, not a loading fallback, when the panel opens again on %s',
        async (route) => {
            setPageRoute(route);
            mockActivePanel.set('distribution');
            render(LayoutWorkspaceTestWrapper, { props: defaultProps });

            (await screen.findByTestId('distribution-pick-metadata-city')).click();
            await tick();
            // While its groups load, the panel reports a fallback group.
            screen.getByTestId('distribution-select-metadata-undefined').click();
            await tick();
            mockActivePanel.set('none');
            await tick();
            mockActivePanel.set('distribution');

            expect(await screen.findByTestId('distribution-selected')).toHaveTextContent(
                'metadata/city'
            );
        }
    );
});

describe('annotation label pruning', () => {
    it('waits for the counts refetch before pruning selected labels', async () => {
        vi.mocked(useImageAnnotationCounts).mockReturnValue({
            data: [{ label_name: 'cat', total_count: 2, current_count: 1 }],
            isFetching: true
        } as unknown as ReturnType<typeof useImageAnnotationCounts>);
        setPageRoute(APP_ROUTES.images);

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        const { setAnnotationCounts, pruneInvalidSelections } =
            vi.mocked(useAnnotationsFilter).mock.results[0].value;
        expect(setAnnotationCounts).toHaveBeenCalled();
        expect(pruneInvalidSelections).not.toHaveBeenCalled();
    });
});

describe('video frame annotation counts', () => {
    it.each([
        { route: APP_ROUTES.frames, enabled: true },
        { route: APP_ROUTES.images, enabled: false }
    ])('requests the frame counts on $route: $enabled', async ({ route, enabled }) => {
        const frameCounts = [{ label_name: 'car', total_count: 2, current_count: 1 }];
        vi.mocked(useVideoFrameAnnotationCounts).mockReturnValueOnce({
            data: frameCounts,
            isFetching: false
        } as unknown as ReturnType<typeof useVideoFrameAnnotationCounts>);
        setPageRoute(route);

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        const [[getParams]] = vi.mocked(useVideoFrameAnnotationCounts).mock.calls;
        expect(getParams()).toEqual({ collectionId: 'test-collection-id', filter: {}, enabled });
        const { setAnnotationCounts } = vi.mocked(useAnnotationsFilter).mock.results[0].value;
        expect(setAnnotationCounts.mock.calls.flat().includes(frameCounts)).toBe(enabled);
    });

    it('requests no frame counts while every annotation source is hidden', async () => {
        vi.mocked(useAnnotationCollectionsFilter).mockReturnValueOnce({
            selectedCollectionIds: writable([]),
            allSourcesHidden: writable(true)
        } as unknown as ReturnType<typeof useAnnotationCollectionsFilter>);
        setPageRoute(APP_ROUTES.frames);

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        const [[getParams]] = vi.mocked(useVideoFrameAnnotationCounts).mock.calls;
        expect(getParams().enabled).toBe(false);
    });
});

describe('mcap-sequences annotation counts', () => {
    it('feeds the sequence counts to the label filter', async () => {
        const sequenceCounts = [{ label_name: 'car', total_count: 2, current_count: 1 }];
        vi.mocked(useMcapSequenceAnnotationCounts).mockReturnValue({
            data: sequenceCounts,
            isFetching: false
        } as unknown as ReturnType<typeof useMcapSequenceAnnotationCounts>);
        setPageRoute(APP_ROUTES.mcapSequences);

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        const { setAnnotationCounts } = vi.mocked(useAnnotationsFilter).mock.results[0].value;
        expect(setAnnotationCounts).toHaveBeenCalledWith(sequenceCounts);
    });

    it('waits for the sequence filter of the shown collection', async () => {
        // The grid page sets the filter collection after the layout reads the new route.
        useMcapSequenceFilters().setCollectionId('previous-collection-id');
        setPageRoute(APP_ROUTES.mcapSequences);

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        const [[getParams]] = vi.mocked(useMcapSequenceAnnotationCounts).mock.calls;
        expect(getParams().enabled).toBe(false);
        useMcapSequenceFilters().setCollectionId('test-collection-id');
        expect(getParams().enabled).toBe(true);
    });
});

describe('mcap-sequences select all', () => {
    const resolveParam = (param: string | (() => string)) =>
        typeof param === 'function' ? param() : param;

    it('uses the mcap_sequences grid', async () => {
        setPageRoute(APP_ROUTES.mcapSequences);

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(defaultProps.data.globalStorage.setLastGridType).toHaveBeenCalledWith(
            'mcap_sequences'
        );
    });

    it('selects all sequences on Ctrl+A', async () => {
        environment.isBrowser = true;
        setPageRoute(APP_ROUTES.mcapSequences);

        const { unmount } = render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'a', ctrlKey: true }));

        const params = vi.mocked(useSelectAll).mock.lastCall!.map(resolveParam);
        expect(params).toEqual(['test-collection-id', 'mcap_sequences']);
        const { handleSelectAll } = vi.mocked(useSelectAll).mock.results.at(-1)!.value;
        expect(handleSelectAll).toHaveBeenCalledOnce();
        unmount();
    });

    it('does not select all on Ctrl+A on a route without select all', async () => {
        environment.isBrowser = true;
        setPageRoute(APP_ROUTES.groups);

        const { unmount } = render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'a', ctrlKey: true }));

        const selectAllCalls = vi
            .mocked(useSelectAll)
            .mock.results.flatMap((result) => result.value.handleSelectAll.mock.calls);
        expect(selectAllCalls).toEqual([]);
        unmount();
    });
});

const defaultProps = {
    data: {
        collection: {
            collection_id: 'test-collection-id',
            dataset_id: 'test-dataset-id',
            name: 'Test Collection',
            sample_type: SampleType.IMAGE,
            total_sample_count: 10
        } as Partial<LayoutLoadResult['collection']> as LayoutLoadResult['collection'],
        collectionHierarchy: [],
        globalStorage: {
            setLastGridType: vi.fn(),
            clearSelectedSamples: vi.fn(),
            clearSelectedSampleAnnotationCrops: vi.fn()
        } as Partial<LayoutLoadResult['globalStorage']> as LayoutLoadResult['globalStorage'],
        sampleSize: writable({ width: 6, height: 6 })
    }
};

// Collection-grid workspace rendering

describe('annotation source colors', () => {
    it('loads the source colors of the dataset of the collection', async () => {
        setPageRoute(APP_ROUTES.images);
        render(LayoutWorkspaceTestWrapper, {
            props: {
                data: {
                    ...defaultProps.data,
                    // Not the route's dataset_id param: the effect must use the collection.
                    collection: {
                        ...defaultProps.data.collection,
                        dataset_id: 'collection-dataset-id'
                    }
                }
            }
        });
        await tick();

        expect(setAnnotationSourceDataset).toHaveBeenCalledWith('collection-dataset-id');
    });
});

describe('+layout.svelte collection-grid workspace', () => {
    it('shows the caption count in the footer on the captions route', async () => {
        // The captions collection has one sample per caption, so its sample count is the caption total.
        setPageRoute(APP_ROUTES.captions);
        mockFilteredCaptionCount.set(3);
        const captionsProps = {
            data: {
                ...defaultProps.data,
                collection: { ...defaultProps.data.collection, total_sample_count: 3 }
            }
        };

        render(LayoutWorkspaceTestWrapper, { props: captionsProps });
        expect(await screen.findByText('Showing 3 captions')).toBeInTheDocument();

        mockFilteredCaptionCount.set(1);
        expect(await screen.findByText('Showing 1 of 3 captions')).toBeInTheDocument();
    });

    it('renders filter panel on images route', async () => {
        setPageRoute(APP_ROUTES.images);
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.getByTestId('filter-panel-body')).toBeInTheDocument();
    });

    it('renders filter panel on annotations route', async () => {
        setPageRoute(APP_ROUTES.annotations);
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.getByTestId('filter-panel-body')).toBeInTheDocument();
    });

    it('renders filter panel on videos route', async () => {
        setPageRoute(APP_ROUTES.videos);
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.getByTestId('filter-panel-body')).toBeInTheDocument();
    });

    it('renders filter panel on frames route', async () => {
        setPageRoute(APP_ROUTES.frames);
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.getByTestId('filter-panel-body')).toBeInTheDocument();
    });

    it('renders filter panel on groups route', async () => {
        setPageRoute(APP_ROUTES.groups);
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.getByTestId('filter-panel-body')).toBeInTheDocument();
    });

    it('renders the filter panel on mcap-sequences route', async () => {
        setPageRoute(APP_ROUTES.mcapSequences);
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.getByTestId('filter-panel-body')).toBeInTheDocument();
    });

    it('renders child route content on images route', async () => {
        setPageRoute(APP_ROUTES.images);
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.getByTestId('layout-test-child')).toBeInTheDocument();
    });
});

describe('top header', () => {
    it.each([APP_ROUTES.mcapSequences, APP_ROUTES.videos, APP_ROUTES.videoDetails])(
        'shows the top header on %s',
        async (route) => {
            setPageRoute(route);
            render(LayoutWorkspaceTestWrapper, { props: defaultProps });
            await tick();

            expect(screen.getByTestId('layout-header')).toBeInTheDocument();
        }
    );

    it.each([
        APP_ROUTES.pointCloudLabeling,
        APP_ROUTES.imageDetails,
        APP_ROUTES.annotationDetails,
        APP_ROUTES.framesDetails
    ])('hides the top header on %s', async (route) => {
        setPageRoute(route);
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.queryByTestId('layout-header')).not.toBeInTheDocument();
        expect(screen.getByTestId('layout-test-child')).toBeInTheDocument();
    });
});

// Slot in the filter panel

describe('filter panel slot', () => {
    it.each([
        { route: APP_ROUTES.images, isShown: true },
        { route: APP_ROUTES.mcapSequences, isShown: true },
        { route: APP_ROUTES.videos, isShown: false },
        { route: APP_ROUTES.captions, isShown: false }
    ])('is only on the image and MCAP grids: $route', async ({ route, isShown }) => {
        registry['grid.filter-panel'] = [FakeNamedFilter];
        setPageRoute(route);
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        const slotItems = within(screen.getByTestId('filter-panel-body')).queryAllByTestId(
            'fake-named-filter'
        );
        expect(slotItems).toHaveLength(isShown ? 1 : 0);
    });
});

// Details routes bypass the workspace

describe('+layout.svelte details-route bypass', () => {
    it('does NOT render filter panel on image-details route', async () => {
        setPageRoute(APP_ROUTES.imageDetails);
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.queryByTestId('filter-panel-body')).not.toBeInTheDocument();
    });

    it('still renders child content on image-details route', async () => {
        setPageRoute(APP_ROUTES.imageDetails);
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.getByTestId('layout-test-child')).toBeInTheDocument();
    });

    it('does NOT render filter panel on annotation-details route', async () => {
        setPageRoute(APP_ROUTES.annotationDetails);
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.queryByTestId('filter-panel-body')).not.toBeInTheDocument();
    });

    it('still renders child content on annotation-details route', async () => {
        setPageRoute(APP_ROUTES.annotationDetails);
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.getByTestId('layout-test-child')).toBeInTheDocument();
    });

    it('does NOT render filter panel on video-details route', async () => {
        setPageRoute(APP_ROUTES.videoDetails);
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.queryByTestId('filter-panel-body')).not.toBeInTheDocument();
    });

    it('still renders child content on video-details route', async () => {
        setPageRoute(APP_ROUTES.videoDetails);
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.getByTestId('layout-test-child')).toBeInTheDocument();
    });

    it('does NOT render workspace frame on frame-details route', async () => {
        setPageRoute(APP_ROUTES.framesDetails);
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.queryByTestId('workspace-body')).not.toBeInTheDocument();
    });

    it('still renders child content on frame-details route', async () => {
        setPageRoute(APP_ROUTES.framesDetails);
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.getByTestId('layout-test-child')).toBeInTheDocument();
    });
});

// Filter sidebar collapse/expand

describe('filter sidebar collapse/expand', () => {
    it('filter panel is visible (not collapsed) by default', async () => {
        setPageRoute(APP_ROUTES.images);
        mockFilterPanelCollapsed.set(false);

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.getByTestId('filter-panel-body')).toHaveAttribute('aria-hidden', 'false');
    });

    it('filter panel is collapsed when filterPanelCollapsed is true', async () => {
        setPageRoute(APP_ROUTES.images);
        mockFilterPanelCollapsed.set(true);

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.getByTestId('filter-panel-body')).toHaveAttribute('aria-hidden', 'true');
    });

    it('filter panel stays in DOM when collapsed (mount-time effects must still run)', async () => {
        setPageRoute(APP_ROUTES.images);
        mockFilterPanelCollapsed.set(true);

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.getByTestId('filter-panel-body')).toBeInTheDocument();
    });

    it('filter panel is not rendered on a details route regardless of collapse state', async () => {
        setPageRoute(APP_ROUTES.imageDetails);
        mockFilterPanelCollapsed.set(false);

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.queryByTestId('filter-panel-body')).not.toBeInTheDocument();
    });
});

// Right panel – main content stability

describe('right panel – main content stability', () => {
    it('renders child content when no right panel is open', async () => {
        setPageRoute(APP_ROUTES.images);
        mockActivePanel.set('none');

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.getByTestId('layout-test-child')).toBeInTheDocument();
        expect(screen.queryByTestId('pane-group-layout')).not.toBeInTheDocument();
    });

    it.each([APP_ROUTES.images, APP_ROUTES.videos])(
        'opens the sampling wizard alongside %s',
        async (route) => {
            setPageRoute(route);
            mockActivePanel.set('sampling');
            render(LayoutWorkspaceTestWrapper, { props: defaultProps });
            expect(
                await screen.findByRole('region', { name: 'Sampling wizard' })
            ).toBeInTheDocument();
            expect(screen.getByTestId('layout-test-child')).toBeInTheDocument();
        }
    );

    it('child content is still present after opening an evaluationRuns panel', async () => {
        setPageRoute(APP_ROUTES.images);
        mockActivePanel.set('none');

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        mockActivePanel.set('evaluationRuns');
        await tick();

        expect(screen.getByTestId('layout-test-child')).toBeInTheDocument();
        expect(screen.getByTestId('pane-group-layout')).toBeInTheDocument();
    });

    it('child content is still present after closing the panel', async () => {
        setPageRoute(APP_ROUTES.images);
        mockActivePanel.set('evaluationRuns');

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        mockActivePanel.set('none');
        await tick();

        expect(screen.getByTestId('layout-test-child')).toBeInTheDocument();
        expect(screen.queryByTestId('pane-group-layout')).not.toBeInTheDocument();
    });

    it('evaluationRuns panel is not shown on videos route even when requested', async () => {
        setPageRoute(APP_ROUTES.videos);
        mockActivePanel.set('evaluationRuns');

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.queryByTestId('pane-group-layout')).not.toBeInTheDocument();
    });

    it('opens the query editor panel on the videos route', async () => {
        setPageRoute(APP_ROUTES.videos);
        mockActivePanel.set('queryEditor');

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.queryByTestId('pane-group-layout')).toBeInTheDocument();
    });
});

// SidePanelTabs availability

describe('SidePanelTabs availability', () => {
    it('is present on images route', async () => {
        setPageRoute(APP_ROUTES.images);

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.getByTestId('side-panel-tabs')).toBeInTheDocument();
    });

    it('is absent on a details route', async () => {
        setPageRoute(APP_ROUTES.imageDetails);

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.queryByTestId('side-panel-tabs')).not.toBeInTheDocument();
    });

    it('is present on videos route without embeddings', async () => {
        setPageRoute(APP_ROUTES.videos);

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.getByTestId('side-panel-tabs')).toBeInTheDocument();
    });

    it('is absent on a collection-grid route without embeddings', async () => {
        setPageRoute(APP_ROUTES.annotations);

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.queryByTestId('side-panel-tabs')).not.toBeInTheDocument();
    });

    it('is present on annotations route when embeddings exist', async () => {
        setPageRoute(APP_ROUTES.annotations);
        vi.mocked(useHasEmbeddingsModule.useHasEmbeddings).mockReturnValue({
            data: true
        } as Partial<ReturnType<typeof useHasEmbeddingsModule.useHasEmbeddings>> as ReturnType<
            typeof useHasEmbeddingsModule.useHasEmbeddings
        >);

        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        expect(screen.getByTestId('side-panel-tabs')).toBeInTheDocument();
    });
});

describe('leaving a collection', () => {
    // fromStore makes the mocked page reactive, so a new collection ID reruns the layout effects.
    function openCollection(collectionId: Writable<string>): void {
        const shownCollectionId = fromStore(collectionId);
        vi.spyOn(appState, 'page', 'get').mockReturnValue({
            route: { id: APP_ROUTES.images },
            get params() {
                return { dataset_id: 'test-dataset-id', collection_id: shownCollectionId.current };
            }
        } as unknown as typeof appState.page);
    }

    interface FilteredCollectionIds {
        image: string;
        video: string;
    }

    function mockPlotFilters(filteredCollectionIds: FilteredCollectionIds) {
        const updateImagePlotSelection = vi.fn();
        const updateVideoPlotSelection = vi.fn();
        vi.mocked(useImageFilters).mockReturnValueOnce({
            ...useImageFilters(),
            filterParams: writable({ collection_id: filteredCollectionIds.image }),
            updatePlotSelection: updateImagePlotSelection
        } as unknown as ReturnType<typeof useImageFilters>);
        vi.mocked(useVideoFilters).mockReturnValueOnce({
            ...useVideoFilters(),
            filterParams: writable({ collection_id: filteredCollectionIds.video }),
            updatePlotSelection: updateVideoPlotSelection
        });
        return { updateImagePlotSelection, updateVideoPlotSelection };
    }

    it('clears the image and video plot selections of the collection it leaves', async () => {
        const collectionId = writable('c1');
        openCollection(collectionId);
        const { updateImagePlotSelection, updateVideoPlotSelection } = mockPlotFilters({
            image: 'c1',
            video: 'c1'
        });
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        collectionId.set('c2');
        await tick();

        expect(updateImagePlotSelection).toHaveBeenCalledWith(EMPTY_PLOT_SELECTION);
        expect(updateVideoPlotSelection).toHaveBeenCalledWith(EMPTY_PLOT_SELECTION);
    });

    it('clears only the filter that holds the collection it leaves', async () => {
        const collectionId = writable('c1');
        openCollection(collectionId);
        const { updateImagePlotSelection, updateVideoPlotSelection } = mockPlotFilters({
            image: 'c1',
            video: 'v1'
        });
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        collectionId.set('c2');
        await tick();

        expect(updateImagePlotSelection).toHaveBeenCalledWith(EMPTY_PLOT_SELECTION);
        expect(updateVideoPlotSelection).not.toHaveBeenCalled();
    });

    it('keeps the plot selections of the collection it enters', async () => {
        const collectionId = writable('c1');
        openCollection(collectionId);
        const { updateImagePlotSelection, updateVideoPlotSelection } = mockPlotFilters({
            image: 'c2',
            video: 'c2'
        });
        render(LayoutWorkspaceTestWrapper, { props: defaultProps });
        await tick();

        collectionId.set('c2');
        await tick();

        expect(updateImagePlotSelection).not.toHaveBeenCalled();
        expect(updateVideoPlotSelection).not.toHaveBeenCalled();
    });
});
