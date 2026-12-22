import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { readTags } from '#lib/api/lightly_studio_local/index.ts';
import useAuth from '#lib/hooks/useAuth/useAuth.ts';
import { useEditLock } from '#lib/hooks/useEditLock/useEditLock.ts';
import { TEST_EDIT_LOCK_HOLDER } from '#lib/hooks/useEditLock/editLockHolder.testHelpers.ts';
import SegmentTagsHarness from './SegmentTagsHarness.test.svelte';

vi.mock('#lib/hooks/useAuth/useAuth.ts', () => ({ default: vi.fn() }));
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/api/lightly_studio_local/sdk.gen.ts')>()),
    readTags: vi.fn(async ({ path }) => ({
        data: [{ tag_id: path.collection_id, name: `Tag of ${path.collection_id}` }]
    }))
}));

const defaultProps = { tags: [], collectionId: 'collection-1', sampleId: 'sample-1' };

const signInAs = (role: 'labeler' | 'viewer') =>
    vi.mocked(useAuth).mockReturnValue({
        user: { username: role, email: `${role}@example.com`, role },
        token: 'token',
        isAuthenticated: true
    });

describe('SegmentTags options', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        useEditLock().setEditLock('open', TEST_EDIT_LOCK_HOLDER);
        Element.prototype.scrollIntoView = vi.fn();
    });

    it('requests the tags of the current collection only when the popover opens', async () => {
        signInAs('labeler');
        const { rerender } = render(SegmentTagsHarness, { props: defaultProps });
        const toggleOptions = () =>
            userEvent.click(screen.getByRole('button', { name: 'Add tag', hidden: true }));
        expect(readTags).not.toHaveBeenCalled();

        await toggleOptions();
        expect(await screen.findByText('Tag of collection-1')).toBeInTheDocument();
        expect(readTags).toHaveBeenCalledTimes(1);

        await toggleOptions();
        await rerender({ collectionId: 'collection-2' });
        expect(readTags).toHaveBeenCalledTimes(1);

        await toggleOptions();
        expect(await screen.findByText('Tag of collection-2')).toBeInTheDocument();
        expect(screen.queryByText('Tag of collection-1')).not.toBeInTheDocument();
    });

    it('does not let viewers add tags', () => {
        signInAs('viewer');
        render(SegmentTagsHarness, { props: defaultProps });

        expect(screen.queryByRole('button', { name: 'Add tag' })).not.toBeInTheDocument();
    });
});
