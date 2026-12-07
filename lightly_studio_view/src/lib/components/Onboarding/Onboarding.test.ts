import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/svelte';
import { get, writable } from 'svelte/store';
import { useOnboarding, type OnboardingState } from '$lib/hooks';
import type { TourRef } from './Onboarding.steps';
import Onboarding from './Onboarding.svelte';

const { steps, stepsRef, tileElement, visible } = vi.hoisted(() => ({
    steps: { highlightGrid: vi.fn(), highlightDetail: vi.fn(), cleanupMenuHighlight: vi.fn() },
    stepsRef: { current: undefined as TourRef | undefined },
    tileElement: vi.fn(),
    visible: vi.fn()
}));

vi.mock('./Onboarding.steps', () => ({
    DEFAULT_STEP_PLAN: { count: 5, indices: {} },
    tileElement,
    visible,
    createTourSteps: (opts: { ref: TourRef }) => {
        stepsRef.current = opts.ref;
        return steps;
    }
}));
vi.mock('driver.js', () => ({ driver: () => ({ destroy: vi.fn() }) }));
vi.mock('driver.js/dist/driver.css', () => ({}));
vi.mock('$app/navigation', () => ({ goto: vi.fn() }));
vi.mock('$lib/hooks', async () => {
    const onboardingModule = await import('$lib/hooks/useOnboarding/useOnboarding');
    return {
        ...onboardingModule,
        usePostHog: () => ({ ready: Promise.resolve(false), trackEvent: vi.fn() }),
        useGlobalStorage: () => ({
            openFilterPanel: vi.fn(),
            filterPanelCollapsed: writable(false)
        })
    };
});

const defaultProps = {
    enabled: true,
    isImages: true,
    isSampleDetails: false,
    collectionId: 'collection-1',
    collectionType: 'image',
    datasetId: 'dataset-1',
    sampleCount: 3
};

const { state } = useOnboarding();

const renderInState = (initialState: OnboardingState, props: Partial<typeof defaultProps> = {}) => {
    state.set(initialState);
    return render(Onboarding, { props: { ...defaultProps, ...props } });
};

describe('Onboarding', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        localStorage.clear();
        tileElement.mockReturnValue(document.body);
        visible.mockReturnValue(document.body);
    });

    it('shows the invitation for an unseen tour on the images grid', async () => {
        renderInState('unseen');

        expect(await screen.findByText('Explore this collection')).toBeInTheDocument();
    });

    it('highlights the grid while the tour runs on the images grid', async () => {
        renderInState('running');

        await waitFor(() => expect(steps.highlightGrid).toHaveBeenCalled());
    });

    it('does not highlight the grid when no tile is visible', async () => {
        tileElement.mockReturnValue(null);
        renderInState('running');

        await Promise.resolve();
        expect(steps.highlightGrid).not.toHaveBeenCalled();
    });

    it('dismisses the running tour when the user leaves the images grid', async () => {
        renderInState('running', { isImages: false });

        await waitFor(() => expect(get(state)).toBe('finished'));
    });

    it('keeps the running tour on the detail step outside the images grid', async () => {
        state.set('running');
        const { rerender } = render(Onboarding, { props: defaultProps });
        stepsRef.current!.stage = 'detail';

        await rerender({ ...defaultProps, isImages: false, isSampleDetails: true });

        await Promise.resolve();
        expect(get(state)).toBe('running');
    });

    it('dismisses the running tour when the collection changes', async () => {
        const { rerender } = renderInState('running');

        await rerender({ ...defaultProps, collectionId: 'collection-2' });

        await waitFor(() => expect(get(state)).toBe('finished'));
    });

    it('highlights the detail view after the user opens a sample', async () => {
        renderInState('opening_sample', { isImages: false, isSampleDetails: true });

        await waitFor(() => expect(steps.highlightDetail).toHaveBeenCalledOnce());
    });

    it('does not highlight the detail view before it is visible', async () => {
        visible.mockReturnValue(null);
        renderInState('opening_sample', { isImages: false, isSampleDetails: true });

        await new Promise((resolve) => setTimeout(resolve));
        expect(steps.highlightDetail).not.toHaveBeenCalled();
    });
});
