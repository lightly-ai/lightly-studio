import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, render, screen } from '@testing-library/svelte';
import { makeEntry } from '../sampleHistoryFixtures';
import SampleHistoryPanel from './SampleHistoryPanel.svelte';

const NOW = new Date(2026, 11, 2, 12, 0);
const ONE_MINUTE_MS = 60_000;

describe('SampleHistoryPanel', () => {
    beforeEach(() => {
        vi.useFakeTimers();
        vi.setSystemTime(NOW);
    });
    afterEach(() => vi.useRealTimers());

    it('shows the empty state when there are no changes', () => {
        render(SampleHistoryPanel, { props: { entries: [], isLoading: false } });

        expect(
            screen.getByText('No changes yet. Edits to annotations and captions show here.')
        ).toBeInTheDocument();
    });

    it('shows a header for each day', () => {
        const entries = [
            makeEntry({ entry_id: 'a', created_at: new Date(2026, 11, 2, 9, 0) }),
            makeEntry({ entry_id: 'b', created_at: new Date(2026, 10, 28, 9, 0) })
        ];
        render(SampleHistoryPanel, { props: { entries, isLoading: false } });

        expect(screen.getByText('Today')).toBeInTheDocument();
        expect(screen.getByText('Nov 28')).toBeInTheDocument();
        expect(screen.getAllByTestId('sample-history-row')).toHaveLength(2);
    });

    it('updates the relative times while the panel stays open', async () => {
        const entries = [makeEntry({ created_at: NOW })];
        render(SampleHistoryPanel, { props: { entries, isLoading: false } });
        expect(screen.getByText('now')).toBeInTheDocument();

        await act(() => vi.advanceTimersByTime(3 * ONE_MINUTE_MS));

        expect(screen.getByText('3 min')).toBeInTheDocument();
    });
});
