import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/svelte';
import { get, writable } from 'svelte/store';
import { driver } from 'driver.js';
import { useOnboarding, type OnboardingState } from '#lib/hooks/index.ts';
import Onboarding from './Onboarding.svelte';

vi.mock('driver.js', async (importOriginal) => {
    const actual = await importOriginal<typeof import('driver.js')>();
    return { ...actual, driver: vi.fn(actual.driver) };
});
vi.mock('$app/navigation', () => ({ goto: vi.fn() }));
vi.mock('#lib/hooks/index.ts', async () => {
    const onboardingModule = await import('#lib/hooks/useOnboarding/useOnboarding.ts');
    return {
        ...onboardingModule,
        usePostHog: () => ({ ready: Promise.resolve(false), trackEvent: vi.fn() }),
        useGlobalStorage: () => ({
            openFilterPanel: vi.fn(),
            filterPanelCollapsed: writable(false)
        })
    };
});

const GRID_TITLE = 'Browse your collection';
const DETAIL_TITLE = 'Inspect and annotate';
const GRID_TILE_HTML =
    '<div data-testid="images-grid"><div data-testid="sample-grid-item"></div></div>';
const DETAIL_HTML = '<div data-onboarding-detail></div>';

const defaultProps = {
    enabled: true,
    isImages: true,
    isSampleDetails: false,
    collectionId: 'collection-1',
    collectionType: 'image',
    datasetId: 'dataset-1',
    sampleCount: 3
};

const onboarding = useOnboarding();

const renderInState = (initialState: OnboardingState, props: Partial<typeof defaultProps> = {}) => {
    onboarding.state.set(initialState);
    return render(Onboarding, { props: { ...defaultProps, ...props } });
};

const showElements = (html: string) => {
    const fixture = document.createElement('div');
    fixture.dataset.fixture = '';
    fixture.innerHTML = html;
    document.body.appendChild(fixture);
};

// Lets queued microtasks, such as `update()` after a render or a DOM change, run first.
const flushUpdates = () => new Promise((resolve) => setTimeout(resolve));

const waitForTourLoaded = async () => {
    await waitFor(() => expect(driver).toHaveBeenCalled());
    await flushUpdates();
};

describe('Onboarding', () => {
    beforeEach(() => {
        localStorage.clear();
        vi.mocked(driver).mockClear();
        // jsdom has no layout, so give every element a client rect to make it count as visible.
        vi.spyOn(Element.prototype, 'getClientRects').mockReturnValue([
            {}
        ] as unknown as DOMRectList);
    });

    afterEach(() => {
        document.querySelectorAll('[data-fixture]').forEach((fixture) => fixture.remove());
        vi.restoreAllMocks();
    });

    it('shows the invitation for an unseen tour on the images grid', async () => {
        showElements(GRID_TILE_HTML);
        renderInState('unseen');

        expect(await screen.findByText('Explore this collection')).toBeInTheDocument();
    });

    it('highlights the grid when the user replays the tour', async () => {
        showElements(GRID_TILE_HTML);
        renderInState('finished');

        onboarding.requestReplay();

        expect(await screen.findByText(GRID_TITLE)).toBeInTheDocument();
    });

    it('waits for a grid tile before highlighting the grid', async () => {
        renderInState('finished');

        onboarding.requestReplay();
        await waitForTourLoaded();
        expect(screen.queryByText(GRID_TITLE)).not.toBeInTheDocument();

        showElements(GRID_TILE_HTML);
        expect(await screen.findByText(GRID_TITLE)).toBeInTheDocument();
    });

    it('dismisses the running tour when the user leaves the images grid', async () => {
        renderInState('running', { isImages: false });

        await waitFor(() => expect(get(onboarding.state)).toBe('finished'));
    });

    it('dismisses the running tour when the collection changes', async () => {
        const { rerender } = renderInState('running');

        await rerender({ ...defaultProps, collectionId: 'collection-2' });

        await waitFor(() => expect(get(onboarding.state)).toBe('finished'));
    });

    it('highlights the detail view and keeps the tour open after the user opens a sample', async () => {
        showElements(DETAIL_HTML);
        renderInState('opening_sample', { isImages: false, isSampleDetails: true });

        expect(await screen.findByText(DETAIL_TITLE)).toBeInTheDocument();

        showElements('<div></div>');
        await flushUpdates();
        expect(get(onboarding.state)).toBe('running');
        expect(screen.getByText(DETAIL_TITLE)).toBeInTheDocument();
    });

    it('waits for the detail view before highlighting it', async () => {
        renderInState('opening_sample', { isImages: false, isSampleDetails: true });

        await flushUpdates();
        expect(screen.queryByText(DETAIL_TITLE)).not.toBeInTheDocument();

        showElements(DETAIL_HTML);
        expect(await screen.findByText(DETAIL_TITLE)).toBeInTheDocument();
    });
});
