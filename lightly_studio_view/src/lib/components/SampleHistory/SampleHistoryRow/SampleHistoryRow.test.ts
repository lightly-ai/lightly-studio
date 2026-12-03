import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import type { SampleHistoryContext } from '$lib/contexts/SampleHistory.svelte';
import type { ChangeLogEntryView } from '$lib/api/lightly_studio_local';
import { BOX_BEFORE, makeEntry, makeRecord } from '../sampleHistoryFixtures';
import { toHistoryRows } from '../sampleHistoryRows';
import SampleHistoryRowHarness from './SampleHistoryRowHarness.svelte';

const NOW = new Date(2026, 11, 2, 12, 0);

function renderRow(entry: ChangeLogEntryView = makeEntry()) {
    let context: SampleHistoryContext | undefined;
    const [row] = toHistoryRows([entry]);
    render(SampleHistoryRowHarness, {
        props: { row, now: NOW, onContext: (value) => (context = value) }
    });
    return { getContext: () => context! };
}

describe('SampleHistoryRow', () => {
    it('renders the title, verb, time and actor', () => {
        renderRow();

        expect(screen.getByText('toilet')).toBeInTheDocument();
        expect(screen.getByText('moved')).toBeInTheDocument();
        expect(screen.getByText('2 min')).toBeInTheDocument();
        expect(screen.getByText('anna.keller@example.com')).toBeInTheDocument();
    });

    it('shows the old and new values on click and hides them on a second click', async () => {
        const record = makeRecord({
            after: BOX_BEFORE,
            before_label_name: 'bowl',
            after_label_name: 'sink'
        });
        renderRow(makeEntry({ action_types: ['annotation.update_label'], records: [record] }));
        const row = screen.getByTestId('sample-history-row');

        await fireEvent.click(row);
        expect(screen.getByText('bowl')).toBeInTheDocument();
        expect(screen.getByText('sink')).toBeInTheDocument();

        await fireEvent.click(row);
        expect(screen.queryByText('sink')).not.toBeInTheDocument();
    });

    it('shows the old and new box on a crop of the image when a moved row expands', async () => {
        renderRow();

        await fireEvent.click(screen.getByTestId('sample-history-row'));

        const crop = screen.getByTestId('sample-history-crop');
        expect(crop.querySelector('image')).toHaveAttribute('href', '/sample.jpg');
        expect(crop.querySelectorAll('rect')).toHaveLength(2);
        expect(screen.queryByText('x')).not.toBeInTheDocument();
    });

    it('explains an entry with no net change when it expands', async () => {
        renderRow(
            makeEntry({
                action_types: ['annotation.create', 'annotation.delete'],
                has_net_change: false,
                records: [makeRecord({ op: 'create', before: null, after: null })]
            })
        );

        expect(screen.getByText('no net change')).toBeInTheDocument();
        await fireEvent.click(screen.getByTestId('sample-history-row'));
        expect(screen.getByText('It ended as it started.')).toBeInTheDocument();
    });

    it('sets the ghost on hover and clears it when the pointer leaves', async () => {
        const { getContext } = renderRow();
        const row = screen.getByTestId('sample-history-row');

        await fireEvent.mouseEnter(row);
        expect(getContext().ghost).toEqual({
            kind: 'box',
            x: 10,
            y: 20,
            width: 30,
            height: 40,
            isCreate: false
        });
        expect(getContext().labelName).toBe('toilet');
        expect(getContext().annotationId).toBe('a1');

        await fireEvent.mouseLeave(row);
        expect(getContext().ghost).toBeNull();
        expect(getContext().annotationId).toBeNull();
    });
});
