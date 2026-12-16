import { afterEach, describe, expect, it, vi } from 'vitest';
import { render } from '@testing-library/svelte';
import SprayBrushCursor from './SprayBrushCursor.svelte';

describe('SprayBrushCursor', () => {
    afterEach(() => {
        vi.restoreAllMocks();
        document.body.replaceChildren();
    });

    it('shows the brush where the pointer already is', () => {
        vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue(
            new DOMRect(0, 0, 400, 400)
        );
        window.dispatchEvent(new MouseEvent('pointermove', { clientX: 40, clientY: 50 }));

        render(SprayBrushCursor, { props: { radius: 20, isErasing: false } });

        const cursor = document.querySelector('.rounded-full');
        expect(cursor).not.toBeNull();
        expect(cursor?.classList.contains('invisible')).toBe(false);
        expect(cursor).toHaveStyle({ left: '20px', top: '30px' });
    });
});
