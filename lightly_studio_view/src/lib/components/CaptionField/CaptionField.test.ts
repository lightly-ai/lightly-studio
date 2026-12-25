import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { writable } from 'svelte/store';
import { expect, it, vi } from 'vitest';
import { page } from '$app/state';
import type { CaptionView } from '#lib/api/lightly_studio_local/index.ts';
import { updateCaption } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import CaptionField from './CaptionField.svelte';

vi.mock('$app/state', () => import('#lib/testing/mockPage.test.svelte'));
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    updateCaption: vi.fn().mockResolvedValue({ data: {} })
}));

it('saves the caption that it shows after an in-place change', async () => {
    page.data = { globalStorage: { isEditingMode: writable(true) } } as unknown as typeof page.data;
    const onUpdate = vi.fn();
    const propsOf = (sampleId: string) => ({
        caption: { sample_id: sampleId, text: '' } as CaptionView,
        onDeleteCaption: vi.fn(),
        onUpdate
    });
    const { rerender } = render(QueryHarness, {
        component: CaptionField as never,
        childProps: propsOf('caption-1')
    });

    await rerender({ childProps: propsOf('caption-2') });
    await fireEvent.input(screen.getByTestId('caption-input'), { target: { value: 'new' } });
    await fireEvent.click(screen.getByTestId('save-caption-button'));

    await waitFor(() => expect(onUpdate).toHaveBeenCalledOnce());
    expect(updateCaption).toHaveBeenCalledExactlyOnceWith(
        expect.objectContaining({ path: { sample_id: 'caption-2' }, body: { text: 'new' } })
    );
});
