import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { SlotRegistry } from '#lib/extensions/index.ts';
import { registry } from '#lib/extensions/registry.ts';
import FakeGridItem from './FakeGridItem.test.svelte';
import SampleGridItemSlot from './SampleGridItemSlot.svelte';

vi.mock('#lib/extensions/registry.ts', () => ({ registry: {} as SlotRegistry }));

const defaultProps = {
    sampleId: 'sample-1',
    pageSampleIds: ['sample-1', 'sample-2'],
    width: 200
};

describe('SampleGridItemSlot', () => {
    beforeEach(() => {
        delete registry['sample.grid.item'];
    });

    it('renders nothing when nothing is registered', () => {
        const { container } = render(SampleGridItemSlot, { props: defaultProps });

        expect(container.children).toHaveLength(0);
    });

    it('passes the slot props to the registered component', () => {
        registry['sample.grid.item'] = [FakeGridItem];
        render(SampleGridItemSlot, { props: defaultProps });

        const item = screen.getByTestId('fake-grid-item');
        expect(item).toHaveTextContent('sample-1');
        expect(item).toHaveAttribute('data-page-sample-ids', 'sample-1,sample-2');
        expect(item).toHaveAttribute('data-width', '200');
    });

    it('keeps pointer and keyboard events away from the registered component', () => {
        registry['sample.grid.item'] = [FakeGridItem];
        render(SampleGridItemSlot, { props: defaultProps });

        // jsdom does not apply inert, so the test can only check the attribute.
        expect(screen.getByTestId('fake-grid-item').closest('[inert]')).toBeInTheDocument();
    });
});
