import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { scrollIntoViewWhen } from './scrollIntoViewWhen';

describe('scrollIntoViewWhen', () => {
    let element: HTMLElement;

    beforeEach(() => {
        element = document.createElement('li');
        element.scrollIntoView = vi.fn();
    });

    afterEach(() => {
        vi.restoreAllMocks();
    });

    it('scrolls an active element to the middle', () => {
        scrollIntoViewWhen(element, true);

        expect(element.scrollIntoView).toHaveBeenCalledExactlyOnceWith({
            block: 'center',
            behavior: 'smooth'
        });
    });

    it('scrolls only when the element becomes active', () => {
        const { update } = scrollIntoViewWhen(element, false);
        update(false);
        expect(element.scrollIntoView).not.toHaveBeenCalled();

        update(true);
        expect(element.scrollIntoView).toHaveBeenCalledOnce();
    });

    it('does not animate when the user prefers reduced motion', () => {
        vi.spyOn(window, 'matchMedia').mockImplementation(
            (query) => ({ matches: query === '(prefers-reduced-motion: reduce)' }) as MediaQueryList
        );

        scrollIntoViewWhen(element, true);

        expect(element.scrollIntoView).toHaveBeenCalledExactlyOnceWith({
            block: 'center',
            behavior: 'auto'
        });
    });
});
