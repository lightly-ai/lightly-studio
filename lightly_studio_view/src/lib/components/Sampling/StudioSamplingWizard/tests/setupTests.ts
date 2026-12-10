import { fireEvent, render, screen } from '@testing-library/svelte';
import { vi } from 'vitest';
import { writable } from 'svelte/store';
import { QueryClient } from '@tanstack/svelte-query';
import {
    createImagesInfiniteOptions,
    type ImagesInfiniteParams
} from '$lib/hooks/useImagesInfinite';
import { useInvalidateAnnotationGridQueries } from '$lib/hooks/useInvalidateAnnotationGridQueries';
import StudioSamplingWizard from '../SamplingWizardHarness.test.svelte';

const {
    createSampling,
    createTag,
    addSampleIdsToTagId,
    readImages,
    loadTags,
    previewSampling,
    clearSelectAllSnapshot,
    setAllSelectedSampleIds,
    trackEvent
} = vi.hoisted(() => ({
    createSampling: vi.fn(),
    createTag: vi.fn(),
    addSampleIdsToTagId: vi.fn(),
    readImages: vi.fn(),
    loadTags: vi.fn(),
    previewSampling: vi.fn(),
    clearSelectAllSnapshot: vi.fn(),
    setAllSelectedSampleIds: vi.fn(),
    trackEvent: vi.fn()
}));
vi.mock('$lib/api/lightly_studio_local/sdk.gen', () => ({
    previewSampling,
    createSampling,
    createTag,
    addSampleIdsToTagId,
    readImages
}));
const selectedSampleIdsByCollection = writable<Record<string, Set<string>>>({});
vi.mock('$lib/hooks', async () => ({
    ...(await import('$lib/hooks/useSubmitCombinationSelection/buildSamplingRequest')),
    ...(await import('$lib/hooks/useStrategyBuilder')),
    useGlobalStorage: () => ({
        clearSelectAllSnapshot,
        setAllSelectedSampleIds,
        selectedSampleIdsByCollection
    }),
    useInvalidateAnnotationGridQueries,
    useTags: () => ({ loadTags }),
    usePostHog: () => ({ trackEvent })
}));
const collectionId = 'c';
const props = {
    collectionId,
    client: new QueryClient(),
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
beforeEach(() => {
    vi.resetAllMocks();
    selectedSampleIdsByCollection.set({});
    setAllSelectedSampleIds.mockImplementation((id, ids) => {
        selectedSampleIdsByCollection.update((all) => ({ ...all, [id]: ids }));
    });
    props.client.clear();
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
    saveButton,
    createSampling,
    createTag,
    addSampleIdsToTagId,
    readImages,
    loadTags,
    previewSampling,
    clearSelectAllSnapshot,
    setAllSelectedSampleIds,
    selectedSampleIdsByCollection,
    trackEvent,
    publishCount
};
