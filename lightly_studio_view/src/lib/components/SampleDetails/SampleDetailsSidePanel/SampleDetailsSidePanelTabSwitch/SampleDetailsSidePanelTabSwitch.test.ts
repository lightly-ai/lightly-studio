import { beforeEach, describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import { get } from 'svelte/store';
import { useGlobalStorage } from '$lib/hooks/useGlobalStorage';
import SampleDetailsSidePanelTabSwitch from './SampleDetailsSidePanelTabSwitch.svelte';

const { sampleDetailsSidePanelTab } = useGlobalStorage();

describe('SampleDetailsSidePanelTabSwitch', () => {
    beforeEach(() => sampleDetailsSidePanelTab.set('details'));

    it('shows Details and History with the change count', () => {
        render(SampleDetailsSidePanelTabSwitch, { props: { historyCount: 4 } });

        expect(screen.getByRole('tab', { name: 'Details' })).toHaveAttribute(
            'aria-selected',
            'true'
        );
        expect(screen.getByRole('tab', { name: /History/ })).toHaveTextContent('4');
    });

    it('selects History on click', async () => {
        render(SampleDetailsSidePanelTabSwitch, { props: { historyCount: 0 } });

        await fireEvent.click(screen.getByRole('tab', { name: /History/ }));

        expect(get(sampleDetailsSidePanelTab)).toBe('history');
    });

    it('toggles the tab when the user presses h', async () => {
        render(SampleDetailsSidePanelTabSwitch, { props: { historyCount: 0 } });

        await fireEvent.keyDown(window, { key: 'h' });
        expect(get(sampleDetailsSidePanelTab)).toBe('history');

        await fireEvent.keyDown(window, { key: 'h' });
        expect(get(sampleDetailsSidePanelTab)).toBe('details');
    });

    it('ignores h while the user types in a field', async () => {
        render(SampleDetailsSidePanelTabSwitch, { props: { historyCount: 0 } });
        const input = document.createElement('input');
        document.body.appendChild(input);

        await fireEvent.keyDown(input, { key: 'h' });

        expect(get(sampleDetailsSidePanelTab)).toBe('details');
        input.remove();
    });
});
