import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/svelte';
import { flushSync } from 'svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { SlotRegistry } from '#lib/extensions/index.ts';
import { registry } from '#lib/extensions/registry.ts';
import ExtensionSlot from './ExtensionSlot.svelte';
import FakeSlotItem from './FakeSlotItem.test.svelte';
import FakeSlotWrapper, {
    resetFakeSlotWrapper,
    setFakeSlotWrapper
} from './FakeSlotWrapper.test.svelte';
import WrapSlotHarness from './WrapSlotHarness.test.svelte';

vi.mock('#lib/extensions/registry.ts', () => ({ registry: {} as SlotRegistry }));

const addSlotProps = {
    name: 'sample.details.side-panel' as const,
    props: { sampleId: 'sample-1' }
};

describe('ExtensionSlot', () => {
    beforeEach(() => {
        for (const name of Object.keys(registry) as (keyof SlotRegistry)[]) {
            delete registry[name];
        }
        resetFakeSlotWrapper();
    });

    describe('add slot', () => {
        it('renders nothing when nothing is registered', () => {
            const { container } = render(ExtensionSlot, { props: addSlotProps });

            expect(container.children).toHaveLength(0);
        });

        it('renders each registered component with the slot props', () => {
            registry['sample.details.side-panel'] = [FakeSlotItem, FakeSlotItem];
            render(ExtensionSlot, { props: addSlotProps });

            const items = screen.getAllByTestId('fake-slot-item').map((item) => item.textContent);
            expect(items).toEqual(['sample-1', 'sample-1']);
        });
    });

    describe('wrap slot', () => {
        it('renders the default content without an argument when nothing is registered', () => {
            render(WrapSlotHarness);

            expect(screen.getByTestId('default')).toHaveTextContent('own order');
        });

        it('passes the default content as fallback to the registered component', () => {
            registry['sample.details.navigation'] = FakeSlotWrapper;
            setFakeSlotWrapper({ hrefs: { previousHref: null, nextHref: '/next' } });
            render(WrapSlotHarness);

            const wrapper = screen.getByTestId('fake-slot-wrapper');
            expect(wrapper).toHaveTextContent('sample-1');
            expect(wrapper).toHaveAttribute('data-target-href', '/samples/target-sample');
            expect(screen.getByTestId('default')).toHaveTextContent('/next');
        });

        it('lets the registered component leave out the fallback', () => {
            registry['sample.details.navigation'] = FakeSlotWrapper;
            setFakeSlotWrapper({ rendersFallback: false });
            render(WrapSlotHarness);

            expect(screen.getByTestId('fake-slot-wrapper')).toBeInTheDocument();
            expect(screen.queryByTestId('default')).not.toBeInTheDocument();
        });

        it('updates the default content in place when the fallback argument changes', () => {
            registry['sample.details.navigation'] = FakeSlotWrapper;
            setFakeSlotWrapper({ hrefs: { previousHref: null, nextHref: '/first' } });
            render(WrapSlotHarness);
            const defaultContent = screen.getByTestId('default');

            setFakeSlotWrapper({ hrefs: { previousHref: null, nextHref: '/second' } });
            flushSync();

            expect(screen.getByTestId('default')).toBe(defaultContent);
            expect(defaultContent).toHaveTextContent('/second');
        });
    });
});
