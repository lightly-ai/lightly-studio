import { render, screen, waitFor, within } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { get } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import * as appState from '$app/state';
import { useGlobalStorage } from '#lib/hooks/index.ts';
import BulkClassificationPanelContainer from './BulkClassificationPanelContainer.svelte';

const mocks = vi.hoisted(() => ({
    addClass: vi.fn(),
    sources: { data: undefined as { name: string }[] | undefined, isSuccess: false }
}));

vi.mock('#lib/hooks/index.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    useAnnotationCollections: () => mocks.sources,
    useAnnotationLabels: () => ({
        data: [{ annotation_label_name: 'cat' }, { annotation_label_name: 'dog' }]
    }),
    useBulkCreateClassifications: () => ({ addClass: mocks.addClass })
}));

const COLLECTION_ID = 'col-1';
const OTHER_COLLECTION_ID = 'col-2';
const defaultProps = { collectionId: COLLECTION_ID };

const storage = useGlobalStorage();

const setSources = (names: string[]) => {
    mocks.sources = { data: names.map((name) => ({ name })), isSuccess: true };
};

const sourcePicker = () => screen.getByRole('combobox', { name: /^Annotation source/ });
const classPicker = () => screen.getByRole('combobox', { name: /^Annotation class/ });

// The exact name, because the placeholder also contains the default source name.
const expectSource = (name: string) =>
    expect(sourcePicker()).toHaveAccessibleName(`Annotation source ${name}`);

const pick = async (picker: HTMLElement, name: string) => {
    const user = userEvent.setup();
    await user.click(picker);
    await user.click(await screen.findByRole('option', { name }));
};

const applyClass = async () => {
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: /Add annotation class/ }));
    const dialog = await screen.findByRole('dialog');
    await user.click(within(dialog).getByRole('button', { name: /Add annotation class/ }));
};

const selectedIds = () => get(storage.getSelectedSampleIds(COLLECTION_ID));

describe('BulkClassificationPanelContainer', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mocks.addClass.mockResolvedValue(undefined);
        setSources(['ground_truth', 'annotation']);
        vi.spyOn(appState, 'page', 'get').mockReturnValue({
            params: { dataset_id: 'root-1' }
        } as unknown as typeof appState.page);
        storage.lastAnnotationSource.set({});
        storage.setIsEditingMode(true);
        storage.clearSelectedSamples(OTHER_COLLECTION_ID);
        storage.clearSelectAllSnapshot(COLLECTION_ID);
        storage.setAllSelectedSampleIds(COLLECTION_ID, new Set(['s1', 's2']));
    });

    it('is hidden outside of editing mode', () => {
        storage.setIsEditingMode(false);
        render(BulkClassificationPanelContainer, { props: defaultProps });

        expect(screen.queryByText('Selected images: 2')).not.toBeInTheDocument();
    });

    it.each([
        ['the default source', ['ground_truth', 'annotation'], 'annotation'],
        ['the first source without a default source', ['ground_truth', 'model_v1'], 'ground_truth'],
        ['a new default source without any sources', [], 'annotation']
    ])('preselects %s', (_, sourceNames, expectedName) => {
        setSources(sourceNames);
        render(BulkClassificationPanelContainer, { props: defaultProps });

        expectSource(expectedName);
    });

    it('preselects the last used source', () => {
        storage.updateLastAnnotationSource(COLLECTION_ID, 'ground_truth');
        render(BulkClassificationPanelContainer, { props: defaultProps });

        expectSource('ground_truth');
    });

    it('preselects no source until the sources are loaded', () => {
        mocks.sources = { data: undefined, isSuccess: false };
        render(BulkClassificationPanelContainer, { props: defaultProps });

        expectSource('Select an annotation source');
    });

    it('applies the picked class and source, then clears the selection', async () => {
        const snapshot = { filter: { filter_type: 'image' as const }, size: 2 };
        storage.setSelectAllSnapshot(COLLECTION_ID, snapshot);
        render(BulkClassificationPanelContainer, { props: defaultProps });

        await pick(sourcePicker(), 'ground_truth');
        await pick(classPicker(), 'dog');
        await applyClass();

        expect(mocks.addClass).toHaveBeenCalledExactlyOnceWith({
            collectionId: COLLECTION_ID,
            selectedIds: new Set(['s1', 's2']),
            className: 'dog',
            sourceName: 'ground_truth',
            selectAllSnapshot: snapshot,
            rootCollectionId: 'root-1'
        });
        await waitFor(() => expect(selectedIds().size).toBe(0));
        expect(get(storage.lastAnnotationSource)[COLLECTION_ID]).toBe('ground_truth');
    });

    it('keeps the selection when applying fails', async () => {
        mocks.addClass.mockRejectedValue(new Error('failed'));
        render(BulkClassificationPanelContainer, { props: defaultProps });

        await pick(classPicker(), 'dog');
        await applyClass();

        await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
        expect(mocks.addClass).toHaveBeenCalledOnce();
        expect(selectedIds()).toEqual(new Set(['s1', 's2']));
        expect(classPicker()).toHaveTextContent('dog');
        expect(screen.getByRole('button', { name: /Add annotation class/ })).toBeEnabled();
    });

    it('starts with an empty class and the default source in another collection', async () => {
        const { rerender } = render(BulkClassificationPanelContainer, { props: defaultProps });
        await pick(sourcePicker(), 'ground_truth');
        await pick(classPicker(), 'dog');

        await rerender({ collectionId: OTHER_COLLECTION_ID });

        expect(screen.getByText('Selected images: 0')).toBeInTheDocument();
        expectSource('annotation');
        expect(classPicker()).toHaveTextContent('Select an annotation class');
    });
});
