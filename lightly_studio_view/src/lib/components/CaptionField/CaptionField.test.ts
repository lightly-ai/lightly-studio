import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { writable } from 'svelte/store';
import { toast } from 'svelte-sonner';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { page } from '$app/state';
import type { CaptionView } from '#lib/api/lightly_studio_local/index.ts';
import { updateCaption } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import CaptionField from './CaptionField.svelte';

vi.mock('$app/state', () => import('#lib/testing/mockPage.test.svelte'));
vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn(), success: vi.fn() } }));
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    updateCaption: vi.fn()
}));

const onUpdate = vi.fn();
const onDeleteCaption = vi.fn();

const propsOf = (text: string, sampleId = 'caption-1') => ({
    caption: { sample_id: sampleId, text } as CaptionView,
    onDeleteCaption,
    onUpdate
});

const renderCaption = (text: string) => {
    const { rerender } = render(QueryHarness, {
        component: CaptionField as never,
        childProps: propsOf(text)
    });
    return {
        showCaption: (newText: string, sampleId?: string) =>
            rerender({ childProps: propsOf(newText, sampleId) })
    };
};

const getInput = () => screen.getByTestId('caption-input');
const getSaveButton = () => screen.getByTestId('save-caption-button');
const typeText = (value: string) => fireEvent.input(getInput(), { target: { value } });

const setEditingMode = (isEditing: boolean) => {
    page.data = {
        globalStorage: { isEditingMode: writable(isEditing) }
    } as unknown as typeof page.data;
};

describe('CaptionField', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        vi.mocked(updateCaption).mockResolvedValue({ data: {} } as never);
        setEditingMode(true);
    });

    it('shows only the text outside of edit mode', () => {
        setEditingMode(false);
        renderCaption('a cat');

        expect(screen.getByText('a cat')).toBeInTheDocument();
        expect(screen.queryByTestId('caption-input')).not.toBeInTheDocument();
    });

    it('saves the caption that it shows after an in-place change', async () => {
        const { showCaption } = renderCaption('');

        await showCaption('', 'caption-2');
        await typeText('new');
        await fireEvent.click(getSaveButton());

        await waitFor(() => expect(onUpdate).toHaveBeenCalledOnce());
        expect(updateCaption).toHaveBeenCalledExactlyOnceWith(
            expect.objectContaining({ path: { sample_id: 'caption-2' }, body: { text: 'new' } })
        );
    });

    it('drops the unsaved edit when it shows another caption', async () => {
        const { showCaption } = renderCaption('a cat');
        await typeText('a black cat');

        await showCaption('a dog', 'caption-2');

        expect(getInput()).toHaveValue('a dog');
    });

    it('stays empty after the user clears it', async () => {
        renderCaption('a cat');

        await typeText('');

        expect(getInput()).toHaveValue('');
    });

    it('takes a new caption text when there is no unsaved edit', async () => {
        const { showCaption } = renderCaption('a cat');

        await showCaption('a dog');

        expect(getInput()).toHaveValue('a dog');
        expect(getSaveButton()).toBeDisabled();
    });

    it('takes a new caption text after a save', async () => {
        const { showCaption } = renderCaption('a cat');
        await typeText('a black cat');
        await fireEvent.click(getSaveButton());
        await waitFor(() => expect(onUpdate).toHaveBeenCalledOnce());
        await showCaption('a black cat');

        await showCaption('a dog');

        expect(getInput()).toHaveValue('a dog');
    });

    it.each(['a black cat', ''])(
        'keeps the unsaved edit "%s" on a new caption text',
        async (edit) => {
            const { showCaption } = renderCaption('a cat');
            await typeText(edit);

            await showCaption('a dog');

            expect(getInput()).toHaveValue(edit);
        }
    );

    it('keeps an edit back to the original text on a second new caption text', async () => {
        const { showCaption } = renderCaption('a cat');
        await typeText('a black cat');
        await showCaption('a dog');
        await typeText('a cat');

        await showCaption('a bird');

        expect(getInput()).toHaveValue('a cat');
    });

    it('takes a new caption text after the user types the current one', async () => {
        const { showCaption } = renderCaption('a cat');
        await typeText('a black cat');
        await showCaption('a dog');
        await typeText('a dog');

        await showCaption('a bird');

        expect(getInput()).toHaveValue('a bird');
        expect(getSaveButton()).toBeDisabled();
    });

    it.each(['', '   '])('does not save the blank text "%s"', async (blankText) => {
        renderCaption('a cat');
        await typeText(blankText);

        expect(getSaveButton()).toBeDisabled();
        await fireEvent.keyDown(getInput(), { key: 'Enter' });

        expect(getInput()).toBeEnabled();
        expect(updateCaption).not.toHaveBeenCalled();
    });

    it('saves on Enter but not on Shift+Enter', async () => {
        renderCaption('a cat');
        await typeText('a dog');

        await fireEvent.keyDown(getInput(), { key: 'Enter', shiftKey: true });
        expect(getInput()).toBeEnabled();
        expect(updateCaption).not.toHaveBeenCalled();

        await fireEvent.keyDown(getInput(), { key: 'Enter' });
        await waitFor(() => expect(onUpdate).toHaveBeenCalledOnce());
        expect(updateCaption).toHaveBeenCalledExactlyOnceWith(
            expect.objectContaining({ body: { text: 'a dog' } })
        );
    });

    it('keeps the typed text when the save fails', async () => {
        vi.mocked(updateCaption).mockRejectedValue(new Error('Server error'));
        renderCaption('a cat');
        await typeText('a dog');

        await fireEvent.click(getSaveButton());

        await waitFor(() => expect(toast.error).toHaveBeenCalledOnce());
        await waitFor(() => expect(getSaveButton()).toBeEnabled());
        expect(getInput()).toHaveValue('a dog');
        expect(onUpdate).not.toHaveBeenCalled();
    });

    it('keeps the arrow keys and Space away from the viewer', async () => {
        const viewerListener = vi.fn();
        document.addEventListener('keydown', viewerListener);
        renderCaption('a cat');

        for (const key of ['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight']) {
            await fireEvent.keyDown(getInput(), { key });
        }
        await fireEvent.keyDown(getInput(), { key: ' ', code: 'Space' });
        expect(viewerListener).not.toHaveBeenCalled();

        await fireEvent.keyDown(getInput(), { key: 'a' });
        expect(viewerListener).toHaveBeenCalledOnce();
        document.removeEventListener('keydown', viewerListener);
    });

    it('calls onDeleteCaption on a click on the delete button', async () => {
        renderCaption('a cat');

        await fireEvent.click(screen.getByTestId('delete-caption-button'));

        expect(onDeleteCaption).toHaveBeenCalledOnce();
    });
});
