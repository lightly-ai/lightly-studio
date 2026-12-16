import { fireEvent, render, screen } from '@testing-library/svelte';
import { vi } from 'vitest';
import { writable } from 'svelte/store';
import { readAnnotationCollectionsOptions } from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
import type { AnnotationCollectionView } from '$lib/api/lightly_studio_local';
import { QueryClient } from '@tanstack/svelte-query';
import {
    createImagesInfiniteOptions,
    type ImagesInfiniteParams
} from '$lib/hooks/useImagesInfinite';
import { useInvalidateAnnotationGridQueries } from '$lib/hooks/useInvalidateAnnotationGridQueries';
import StudioSamplingWizard from '../SamplingWizardHarness.test.svelte';

const {
    createSampling,
    countSamplingPreselection,
    hasEmbeddings,
    createTag,
    addSampleIdsToTagId,
    readAnnotationCollections,
    getMetadataInfo,
    readAnnotationLabels,
    readImages,
    getAllVideos,
    loadTags,
    previewSampling,
    clearSelectAllSnapshot,
    setAllSelectedSampleIds,
    trackEvent
} = vi.hoisted(() => ({
    createSampling: vi.fn(),
    countSamplingPreselection: vi.fn(),
    hasEmbeddings: vi.fn(),
    createTag: vi.fn(),
    addSampleIdsToTagId: vi.fn(),
    readAnnotationCollections: vi.fn(),
    getMetadataInfo: vi.fn(),
    readAnnotationLabels: vi.fn(),
    readImages: vi.fn(),
    getAllVideos: vi.fn(),
    loadTags: vi.fn(),
    previewSampling: vi.fn(),
    clearSelectAllSnapshot: vi.fn(),
    setAllSelectedSampleIds: vi.fn(),
    trackEvent: vi.fn()
}));
vi.mock('$lib/api/lightly_studio_local/sdk.gen', () => ({
    getMetadataValueCounts: async () => ({ data: {} }),
    previewSampling,
    createSampling,
    countSamplingPreselection,
    hasEmbeddings,
    createTag,
    addSampleIdsToTagId,
    readImages,
    getAllVideos,
    getMetadataInfo,
    readAnnotationLabels,
    readAnnotationCollections
}));
const defaultTags = [
    { tag_id: 'keepers', name: 'Keepers' },
    { tag_id: 'reviewed', name: 'Reviewed' }
];
const sampleTags = writable(defaultTags);
const tagListLoading = writable(false);
const tagListError = writable<Error | null>(null);
const selectedSampleIdsByCollection = writable<Record<string, Set<string>>>({});
vi.mock('$lib/hooks', async () => ({
    ...(await import('$lib/hooks/useSubmitCombinationSelection/buildSamplingRequest')),
    ...(await import('$lib/hooks/useStrategyBuilder')),
    useGlobalStorage: () => ({
        clearSelectAllSnapshot,
        setAllSelectedSampleIds,
        selectedSampleIdsByCollection
    }),
    ...(await import('$lib/hooks/useAnnotationCollections/useAnnotationCollections')),
    ...(await import('$lib/hooks/useAnnotationLabels/useAnnotationLabels')),
    ...(await import('$lib/hooks/useCategoricalMetadataDistribution')),
    useInvalidateAnnotationGridQueries,
    useTags: () => ({
        loadTags,
        tags: sampleTags,
        isLoading: tagListLoading,
        error: tagListError
    }),
    usePostHog: () => ({ trackEvent })
}));
const collectionId = 'c';
const props = {
    collectionId,
    client: new QueryClient({ defaultOptions: { queries: { retry: false } } }),
    viewParams: { collection_id: collectionId, mode: 'normal' as const },
    onClose: vi.fn()
};
const preview = () => screen.getByRole('button', { name: 'Preview' });
function publishCount(view: ImagesInfiniteParams, count: number) {
    props.client.setQueryData(createImagesInfiniteOptions(view).queryKey, {
        pages: [{ data: [], total_count: count }],
        pageParams: [0]
    });
}
export function setSources(sources: AnnotationCollectionView[]) {
    readAnnotationCollections.mockResolvedValue({ data: sources });
    props.client.setQueryData(
        readAnnotationCollectionsOptions({ path: { collection_id: collectionId } }).queryKey,
        sources
    );
}
beforeEach(() => {
    vi.resetAllMocks();
    hasEmbeddings.mockResolvedValue({ data: true });
    sampleTags.set(defaultTags);
    tagListLoading.set(false);
    tagListError.set(null);
    selectedSampleIdsByCollection.set({});
    setAllSelectedSampleIds.mockImplementation((id, ids) => {
        selectedSampleIdsByCollection.update((all) => ({ ...all, [id]: ids }));
    });
    props.client.clear();
    setSources([]);
    getMetadataInfo.mockResolvedValue({ data: [] });
    readAnnotationLabels.mockResolvedValue({ data: [] });
    publishCount(props.viewParams, 4);
});

async function previewTwo() {
    previewSampling.mockResolvedValue({ data: ['a', 'b'] });
    createTag.mockResolvedValue({ data: { tag_id: 'batch' } });
    addSampleIdsToTagId.mockResolvedValue({ data: true });
    const panel = render(StudioSamplingWizard, props);
    await fireEvent.input(screen.getByRole('spinbutton'), { target: { value: '2' } });
    await fireEvent.click(preview());
    await screen.findByText('2 images selected in the grid.');
    return panel;
}
const saveButton = () => screen.getByRole('button', { name: 'Save tag' });
const nameTag = (value: string) =>
    fireEvent.input(screen.getByLabelText('Result tag'), { target: { value } });

export {
    StudioSamplingWizard,
    props,
    collectionId,
    preview,
    nameTag,
    previewTwo,
    getMetadataInfo,
    readAnnotationLabels,
    saveButton,
    createSampling,
    countSamplingPreselection,
    hasEmbeddings,
    createTag,
    addSampleIdsToTagId,
    readImages,
    getAllVideos,
    loadTags,
    previewSampling,
    clearSelectAllSnapshot,
    setAllSelectedSampleIds,
    selectedSampleIdsByCollection,
    trackEvent,
    publishCount,
    tagListLoading,
    tagListError,
    sampleTags
};
