import { QueryClient } from '@tanstack/svelte-query';
import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Component } from 'svelte';
import { readAnnotationLabelsQueryKey } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { AUTHENTICATION_SESSION_STORAGE_KEY } from '#lib/constants.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import AnnotationClassSelect from './AnnotationClassSelect.svelte';

const COLLECTION_ID = 'collection-1';

const openSelect = async (value: string | null = null) => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
    queryClient.setQueryData(
        readAnnotationLabelsQueryKey({ path: { collection_id: COLLECTION_ID } }),
        [{ annotation_label_name: 'dog' }, { annotation_label_name: 'cat' }]
    );
    const onChange = vi.fn();
    render(QueryHarness, {
        props: {
            component: AnnotationClassSelect as unknown as Component<Record<string, unknown>>,
            childProps: { collectionId: COLLECTION_ID, value, onChange },
            queryClient
        }
    });
    const user = userEvent.setup();
    const trigger = screen.getByRole('combobox', { name: /^Annotation class/ });
    await user.click(trigger);
    return { user, trigger, onChange };
};

describe('AnnotationClassSelect', () => {
    afterEach(() => sessionStorage.clear());

    it('offers the classes of the collection in order', async () => {
        const { user, onChange } = await openSelect();
        expect(screen.getAllByRole('option').map((option) => option.textContent?.trim())).toEqual([
            'cat',
            'dog'
        ]);

        await user.click(screen.getByRole('option', { name: 'dog' }));

        expect(onChange).toHaveBeenCalledExactlyOnceWith('dog');
    });

    it('creates a class from the typed name', async () => {
        const { user, onChange } = await openSelect();

        await user.type(screen.getByPlaceholderText('Select an annotation class'), 'bird{Enter}');

        expect(onChange).toHaveBeenCalledExactlyOnceWith('bird');
    });

    it('shows a new class that is not saved yet', async () => {
        const { trigger } = await openSelect('bird');
        expect(trigger).toHaveTextContent('bird');
    });

    it('does not let a labeler create a class', async () => {
        sessionStorage.setItem(
            AUTHENTICATION_SESSION_STORAGE_KEY,
            JSON.stringify({ token: 'token', user: { role: 'labeler' } })
        );
        const { user, onChange } = await openSelect();

        await user.type(screen.getByPlaceholderText('Select an annotation class'), 'bird{Enter}');

        expect(screen.getByText('No annotation class found.')).toBeInTheDocument();
        expect(onChange).not.toHaveBeenCalled();
    });
});
