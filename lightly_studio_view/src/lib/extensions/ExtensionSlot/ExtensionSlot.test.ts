import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/svelte';
import { createRawSnippet, flushSync } from 'svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { NavigationHrefs, SlotRegistry } from '$lib/extensions';
import { registry } from '$lib/extensions/registry';
import ExtensionSlot from './ExtensionSlot.svelte';
import FakeSlotItem from './FakeSlotItem.test.svelte';
import FakeSlotWrapper from './FakeSlotWrapper.test.svelte';
import { fakeSlotWrapper, resetFakeSlotWrapper } from './fakeSlotWrapper.svelte';

vi.mock('$lib/extensions/registry', () => ({ registry: {} as SlotRegistry }));

const addSlotProps = {
    name: 'sample.details.side-panel' as const,
    props: { sampleId: 'sample-1' }
};

let defaultContentRenders = 0;
const wrapSlotProps = {
    name: 'sample.details.navigation' as const,
    props: { sampleId: 'sample-1' },
    children: createRawSnippet((getHrefs: () => NavigationHrefs | undefined) => ({
        render: () => {
            defaultContentRenders += 1;
            const nextHref = getHrefs?.()?.nextHref ?? 'own order';
            return `<span data-testid="default">${nextHref}</span>`;
        }
    }))
};

describe('ExtensionSlot', () => {
    beforeEach(() => {
        for (const name of Object.keys(registry) as (keyof SlotRegistry)[]) {
            delete registry[name];
        }
        resetFakeSlotWrapper();
        defaultContentRenders = 0;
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
            render(ExtensionSlot, { props: wrapSlotProps });

            expect(screen.getByTestId('default')).toHaveTextContent('own order');
        });

        it('passes the default content as fallback to the registered component', () => {
            registry['sample.details.navigation'] = FakeSlotWrapper;
            fakeSlotWrapper.hrefs = { previousHref: null, nextHref: '/next' };
            render(ExtensionSlot, { props: wrapSlotProps });

            expect(screen.getByTestId('fake-slot-wrapper')).toHaveTextContent('sample-1');
            expect(screen.getByTestId('default')).toHaveTextContent('/next');
        });

        it('lets the registered component leave out the fallback', () => {
            registry['sample.details.navigation'] = FakeSlotWrapper;
            fakeSlotWrapper.rendersFallback = false;
            render(ExtensionSlot, { props: wrapSlotProps });

            expect(screen.getByTestId('fake-slot-wrapper')).toBeInTheDocument();
            expect(screen.queryByTestId('default')).not.toBeInTheDocument();
        });

        it('keeps the default content mounted when the fallback argument changes', () => {
            registry['sample.details.navigation'] = FakeSlotWrapper;
            fakeSlotWrapper.hrefs = { previousHref: null, nextHref: '/first' };
            render(ExtensionSlot, { props: wrapSlotProps });

            fakeSlotWrapper.hrefs = { previousHref: null, nextHref: '/second' };
            flushSync();

            expect(defaultContentRenders).toBe(1);
        });
    });
});
