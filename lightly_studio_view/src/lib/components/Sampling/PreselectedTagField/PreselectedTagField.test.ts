import { fireEvent, render, screen } from '@testing-library/svelte';
import { describe, expect, it, vi } from 'vitest';
import { PreselectedTagField } from '.';

const tags = [
    { tag_id: 'tag-1', name: 'First batch' },
    { tag_id: 'tag-2', name: 'Second batch' }
];

describe('PreselectedTagField', () => {
    it('shows zero available samples when the selected tag covers the whole pool', () => {
        render(PreselectedTagField, {
            tags,
            value: 'tag-1',
            status: 'eligible',
            available: 0,
            onValueChange: vi.fn()
        });

        expect(screen.getByText('Additional samples available: 0')).toBeVisible();
    });

    it('selects a sample tag', async () => {
        const onValueChange = vi.fn();
        render(PreselectedTagField, { tags, onValueChange });

        await fireEvent.keyDown(screen.getByTestId('sampling-preselected-tag-select'), {
            key: 'Enter'
        });
        await fireEvent.pointerUp(await screen.findByText('First batch'));

        expect(onValueChange).toHaveBeenCalledWith('tag-1');
    });

    it('explains when no sample tags are available', () => {
        render(PreselectedTagField, { tags: [], onValueChange: vi.fn() });

        expect(screen.getByTestId('sampling-preselected-tag-select')).toHaveTextContent(
            'No sample tags available'
        );
    });
});
