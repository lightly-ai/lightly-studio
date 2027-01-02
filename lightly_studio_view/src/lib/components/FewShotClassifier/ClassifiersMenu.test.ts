import { fireEvent, render, screen } from '@testing-library/svelte';
import { get, writable } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import * as appState from '$app/state';
import { useClassifiersMenu } from '#lib/hooks/useClassifiers/useClassifiersMenu.ts';
import ClassifiersMenu from './ClassifiersMenu.svelte';

const mocks = vi.hoisted(() => ({
    loadClassifier: vi.fn()
}));

vi.mock('@tanstack/svelte-query', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    useQueryClient: () => ({ invalidateQueries: vi.fn() })
}));

vi.mock('#lib/hooks/useClassifiers/useClassifiers.ts', () => ({
    useClassifiers: () => ({
        error: writable(null),
        classifiers: writable([]),
        classifiersSelected: writable(new Set()),
        isLoading: writable(false),
        classifierSelectionToggle: vi.fn(),
        apply: vi.fn(),
        saveClassifier: vi.fn(),
        loadClassifier: mocks.loadClassifier,
        startRefinement: vi.fn(),
        startCreateClassifier: vi.fn(),
        clearClassifiersSelected: vi.fn()
    })
}));

const COLLECTION_ID = 'collection-1';

describe('ClassifiersMenu', () => {
    beforeEach(() => {
        mocks.loadClassifier.mockReset();
        vi.spyOn(appState, 'page', 'get').mockReturnValue({
            params: { collection_id: COLLECTION_ID }
        } as unknown as typeof appState.page);
        const { openClassifiersMenu, switchToCreateTab } = useClassifiersMenu();
        switchToCreateTab();
        openClassifiersMenu();
    });

    it('loads a JSON classifier file and switches to the manage tab', async () => {
        render(ClassifiersMenu);

        expect(screen.getByRole('button', { name: 'Load Classifier (.json)' })).toBeInTheDocument();
        const input = screen.getByTitle('Load Classifier') as HTMLInputElement;
        expect(input.accept).toBe('.json');

        const file = new File(['{}'], 'classifier.json', { type: 'application/json' });
        await fireEvent.change(input, { target: { files: [file] } });

        expect(mocks.loadClassifier).toHaveBeenCalledWith(expect.any(Event), COLLECTION_ID);
        const event: Event = mocks.loadClassifier.mock.calls[0][0];
        expect((event.target as HTMLInputElement).files?.[0]).toBe(file);
        expect(get(useClassifiersMenu().activeTab)).toBe('manage');
    });
});
