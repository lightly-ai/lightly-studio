import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { toast } from 'svelte-sonner';
import { get, writable } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { SampleView } from '#lib/api/lightly_studio_local/index.ts';
import { useReversibleActions } from '#lib/hooks/useReversibleActions.ts';
import CaptionsItem from './CaptionsItem.svelte';

const mocks = vi.hoisted(() => ({ deleteCaption: vi.fn() }));

vi.mock('$app/state', () => ({
    page: { data: { globalStorage: { isEditingMode: writable(true) } } }
}));
vi.mock('@tanstack/svelte-query', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    createQuery: () => ({ data: undefined })
}));
vi.mock('#lib/hooks/useGlobalStorage.ts', () => ({
    useGlobalStorage: () => ({ isEditingMode: writable(true), ...useReversibleActions() })
}));
vi.mock('#lib/hooks/useCaption/useCaption.ts', () => ({
    useCaption: () => ({ updateCaptionText: vi.fn() })
}));
vi.mock('#lib/hooks/useCreateCaption/useCreateCaption.ts', () => ({
    useCreateCaption: () => ({ createCaption: vi.fn() })
}));
vi.mock('#lib/hooks/useDeleteCaption/useDeleteCaption.ts', () => ({
    useDeleteCaption: () => ({ deleteCaption: mocks.deleteCaption })
}));
vi.mock('svelte-sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const item = {
    sample_id: 'sample-1',
    collection_id: 'collection-1',
    captions: [{ sample_id: 'caption-1', text: 'a cat' }]
} as SampleView;

describe('CaptionsItem', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mocks.deleteCaption.mockReset();
        useReversibleActions().clearReversibleActions();
    });

    it.each([
        { name: 'keeps the undo entry of a deleted caption', error: null, undoEntries: 1 },
        { name: 'removes the undo entry when the delete fails', error: 'refused', undoEntries: 0 }
    ])('$name', async ({ error, undoEntries }) => {
        if (error) mocks.deleteCaption.mockRejectedValue(new Error(error));
        vi.spyOn(console, 'error').mockImplementation(() => undefined);
        render(CaptionsItem, { props: { item, onUpdate: vi.fn() } });

        await fireEvent.click(screen.getByTestId('delete-caption-button'));

        await waitFor(() => expect(error ? toast.error : toast.success).toHaveBeenCalled());
        expect(get(useReversibleActions().reversibleActions)).toHaveLength(undoEntries);
    });
});
