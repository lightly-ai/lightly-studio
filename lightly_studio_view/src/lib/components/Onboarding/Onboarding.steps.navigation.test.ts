import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { DriveStep, PopoverDOM } from 'driver.js';
import { createTourSteps, DEFAULT_STEP_PLAN, tileElement, type TourRef } from './Onboarding.steps';

const PAGE_HTML = `
    <div data-testid="images-grid"><div data-testid="sample-grid-item"></div></div>
    <div data-onboarding-filter-panel></div>
    <div data-onboarding-tag-assign></div>
    <button data-testid="menu-trigger"></button>
    <button data-testid="header-editing-mode-button"></button>
    <button data-testid="side-panel-tabs-embed"></button>
    <div data-onboarding-detail></div>
`;

const removeElement = (selector: string) => document.querySelector(selector)?.remove();

/** Opens and closes the menu content on pointerdown, as the real menu does. */
function toggleMenuContent() {
    const content = document.querySelector('[data-select-content]');
    if (content) {
        content.remove();
        return;
    }
    const newContent = document.createElement('div');
    newContent.setAttribute('data-select-content', '');
    document.body.appendChild(newContent);
}

let latestRef: TourRef | undefined;

function setupTour(overrides: Partial<Parameters<typeof createTourSteps>[0]> = {}) {
    const highlight = vi.fn<(step: DriveStep) => void>();
    const ref: TourRef = {
        tour: { highlight } as unknown as TourRef['tour'],
        stage: null,
        menuHighlightCleanup: null,
        stepPlan: DEFAULT_STEP_PLAN
    };
    latestRef = ref;
    const callbacks = {
        onSkip: vi.fn(),
        onFinish: vi.fn(),
        onStartOnboarding: vi.fn(),
        onOpenFirstSample: vi.fn(),
        openFilterPanel: vi.fn()
    };
    const steps = createTourSteps({
        ref,
        eligible: () => true,
        tile: tileElement,
        isSampleDetails: () => true,
        isFilterPanelCollapsed: () => false,
        ...callbacks,
        ...overrides
    });
    const popover = () => highlight.mock.lastCall![0].popover!;
    // The step callbacks ignore the arguments that driver.js passes.
    const click = (handler: unknown) => (handler as () => void)();

    return {
        ref,
        steps,
        callbacks,
        highlight,
        title: () => popover().title,
        clickNext: () => click(popover().onNextClick),
        clickPrev: () => click(popover().onPrevClick),
        renderFooter: () => {
            const footer = document.createElement('footer');
            const footerButtons = document.createElement('span');
            footer.appendChild(footerButtons);
            const render = popover().onPopoverRender as (dom: Partial<PopoverDOM>) => void;
            render({ footerButtons });
            return footer;
        }
    };
}

const findButton = (footer: HTMLElement, label: string) =>
    [...footer.querySelectorAll('button')].find((button) => button.textContent === label);

describe('onboarding tour navigation', () => {
    beforeEach(() => {
        document.body.innerHTML = PAGE_HTML;
        document
            .querySelector('[data-testid="menu-trigger"]')!
            // The real menu also updates the page after the event.
            .addEventListener('pointerdown', () => queueMicrotask(toggleMenuContent));
        // jsdom does not implement PointerEvent.
        vi.stubGlobal('PointerEvent', MouseEvent);
        // jsdom has no layout, so it reports each element as invisible.
        vi.spyOn(Element.prototype, 'getClientRects').mockReturnValue([
            {}
        ] as unknown as DOMRectList);
        vi.spyOn(globalThis, 'requestAnimationFrame').mockImplementation((callback) => {
            callback(0);
            return 0;
        });
    });

    afterEach(() => {
        // Remove the style that the menu step adds to the document head.
        latestRef?.menuHighlightCleanup?.();
        latestRef = undefined;
        vi.unstubAllGlobals();
        vi.restoreAllMocks();
        document.body.innerHTML = '';
    });

    it('goes through all steps to the tile and back to the grid', async () => {
        const tour = setupTour({ isFilterPanelCollapsed: () => true });

        tour.steps.highlightGrid();
        expect(tour.title()).toBe('Browse your collection');
        tour.clickNext();
        expect(tour.title()).toBe('Filter panel');
        tour.clickNext();
        expect(tour.title()).toBe('Tag your images');
        tour.clickNext();
        await vi.waitFor(() => expect(tour.title()).toBe('Run actions on your data'));
        tour.clickNext();
        expect(tour.title()).toBe('Edit annotations');
        tour.clickNext();
        expect(tour.title()).toBe('Explore the embedding space');
        tour.clickNext();
        expect(tour.title()).toBe('Open an image');

        tour.clickPrev();
        expect(tour.title()).toBe('Explore the embedding space');
        tour.clickPrev();
        expect(tour.title()).toBe('Edit annotations');
        tour.clickPrev();
        await vi.waitFor(() => expect(tour.title()).toBe('Run actions on your data'));
        tour.clickPrev();
        expect(tour.title()).toBe('Tag your images');
        tour.clickPrev();
        expect(tour.title()).toBe('Browse your collection');
    });

    it('goes from the grid to the tag step when the filter panel is open', () => {
        const tour = setupTour();

        tour.steps.highlightGrid();
        tour.clickNext();

        expect(tour.title()).toBe('Tag your images');
        expect(tour.callbacks.openFilterPanel).not.toHaveBeenCalled();
    });

    it('does not start when the user is not eligible', () => {
        const tour = setupTour({ eligible: () => false });

        tour.steps.highlightGrid();

        expect(tour.highlight).not.toHaveBeenCalled();
    });

    it('goes back over optional steps that are not on the page', async () => {
        const tour = setupTour();
        removeElement('[data-testid="side-panel-tabs-embed"]');

        tour.steps.highlightTile();
        tour.clickPrev();
        expect(tour.title()).toBe('Edit annotations');

        removeElement('[data-testid="header-editing-mode-button"]');
        tour.steps.highlightTile();
        tour.clickPrev();
        await vi.waitFor(() => expect(tour.title()).toBe('Run actions on your data'));
    });

    it('goes back from the embedding step to the menu without an edit button', async () => {
        const tour = setupTour();
        removeElement('[data-testid="header-editing-mode-button"]');

        tour.steps.highlightEmbedding();
        tour.clickPrev();

        await vi.waitFor(() => expect(tour.title()).toBe('Run actions on your data'));
    });

    it('skips the tag and menu steps when their elements are not on the page', () => {
        const tour = setupTour();
        removeElement('[data-onboarding-tag-assign]');
        removeElement('[data-testid="menu-trigger"]');

        tour.steps.highlightTagAssign();

        expect(tour.title()).toBe('Edit annotations');
    });

    it('closes the menu when the menu step ends', async () => {
        const tour = setupTour();

        tour.steps.highlightMenuContent();
        await vi.waitFor(() => expect(tour.title()).toBe('Run actions on your data'));
        expect(document.querySelector('[data-select-content]')).not.toBeNull();
        tour.clickNext();

        await vi.waitFor(() => expect(document.querySelector('[data-select-content]')).toBeNull());
        expect(tour.ref.menuHighlightCleanup).toBeNull();
    });

    it('does not show the menu step when the tour ends before the menu opens', async () => {
        const tour = setupTour();

        tour.steps.highlightMenuContent();
        tour.ref.tour = undefined;
        await vi.waitFor(() =>
            expect(document.querySelector('[data-select-content]')).not.toBeNull()
        );
        // Let the pending observer callback run.
        await new Promise((resolve) => setTimeout(resolve));

        expect(tour.highlight).not.toHaveBeenCalled();
    });

    it('marks the current step and offers to skip the tour', () => {
        const tour = setupTour();
        tour.steps.highlightGrid();
        tour.steps.highlightTagAssign();

        const footer = tour.renderFooter();

        const dots = [...footer.querySelectorAll('.driver-tour-dot')];
        expect(dots).toHaveLength(7);
        expect(dots.findIndex((dot) => dot.classList.contains('driver-tour-dot--active'))).toBe(1);
        findButton(footer, 'Skip tour')!.click();
        expect(tour.callbacks.onSkip).toHaveBeenCalledOnce();
    });

    it('opens the first sample from the tile step', () => {
        const tour = setupTour();
        tour.steps.highlightTile();

        findButton(tour.renderFooter(), 'Open sample')!.click();

        expect(tour.callbacks.onOpenFirstSample).toHaveBeenCalledOnce();
    });

    it('finishes on the detail step, which has no skip button', () => {
        const tour = setupTour();

        tour.steps.highlightDetail();
        expect(tour.title()).toBe('Inspect and annotate');
        expect(tour.callbacks.onStartOnboarding).toHaveBeenCalledOnce();
        expect(findButton(tour.renderFooter(), 'Skip tour')).toBeUndefined();
        tour.clickNext();

        expect(tour.callbacks.onFinish).toHaveBeenCalledOnce();
    });

    it('does not show the detail step outside the sample details', () => {
        const tour = setupTour({ isSampleDetails: () => false });

        tour.steps.highlightDetail();

        expect(tour.callbacks.onStartOnboarding).not.toHaveBeenCalled();
        expect(tour.highlight).not.toHaveBeenCalled();
    });
});
