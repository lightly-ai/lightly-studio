import { render, screen, waitFor } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { toast } from 'svelte-sonner';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { removeTagFromSample } from '#lib/api/lightly_studio_local/index.ts';
import { useEditLock } from '#lib/hooks/index.ts';
import { TEST_EDIT_LOCK_HOLDER } from '#lib/hooks/useEditLock/editLockHolder.testHelpers.ts';
import SegmentTagsHarness from './SegmentTagsHarness.test.svelte';

vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn() } }));
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/api/lightly_studio_local/sdk.gen.ts')>()),
    removeTagFromSample: vi.fn()
}));

const onRefetch = vi.fn();
const defaultProps = {
    tags: [{ tag_id: 'tag-1', name: 'Vehicle' }],
    collectionId: 'collection-1',
    sampleId: 'sample-1',
    onRefetch
};

describe('SegmentTags remove tag', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        useEditLock().setEditLock('open', TEST_EDIT_LOCK_HOLDER);
    });

    it('removes the tag from the sample and reloads the tags', async () => {
        vi.mocked(removeTagFromSample).mockResolvedValue({ data: true } as Awaited<
            ReturnType<typeof removeTagFromSample>
        >);
        render(SegmentTagsHarness, { props: defaultProps });

        await userEvent.click(screen.getByRole('button', { name: 'Remove tag Vehicle' }));

        await waitFor(() => expect(onRefetch).toHaveBeenCalledOnce());
        expect(removeTagFromSample).toHaveBeenCalledExactlyOnceWith(
            expect.objectContaining({
                path: { collection_id: 'collection-1', sample_id: 'sample-1', tag_id: 'tag-1' }
            })
        );
        expect(toast.error).not.toHaveBeenCalled();
    });

    it('shows a toast and lets the user try again when the request fails', async () => {
        vi.mocked(removeTagFromSample).mockRejectedValue(new Error('network error'));
        render(SegmentTagsHarness, { props: defaultProps });
        const removeButton = screen.getByRole('button', { name: 'Remove tag Vehicle' });

        await userEvent.click(removeButton);

        await waitFor(() =>
            expect(toast.error).toHaveBeenCalledWith('Failed to remove tag. Please try again.')
        );
        expect(onRefetch).not.toHaveBeenCalled();
        await waitFor(() => expect(removeButton).toBeEnabled());
    });
});
