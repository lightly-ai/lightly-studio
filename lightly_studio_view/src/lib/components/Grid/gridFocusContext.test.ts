import { describe, expect, it, vi } from 'vitest';
import { render } from '@testing-library/svelte';
import type { GridFocusContext } from './gridFocusContext';
import GridFocusContextProbe from './GridFocusContextProbe.test.svelte';

function readContext(providedContext?: GridFocusContext): GridFocusContext {
    let context: GridFocusContext | undefined;
    render(GridFocusContextProbe, {
        props: { providedContext, onRead: (read) => (context = read) }
    });
    if (!context) {
        throw new Error('Expected the probe to read the grid focus context');
    }
    return context;
}

describe('getGridFocusContext', () => {
    it('makes each tile a Tab stop without focus requests outside a grid', () => {
        const context = readContext();

        expect(context.isTabStop(3)).toBe(true);
        expect(context.isFocusRequested(3)).toBe(false);
        expect(() => context.clearFocusRequest()).not.toThrow();
    });

    it('returns the context of the parent grid', () => {
        const gridContext: GridFocusContext = {
            isTabStop: (index) => index === 1,
            isFocusRequested: (index) => index === 2,
            clearFocusRequest: vi.fn()
        };

        expect(readContext(gridContext)).toBe(gridContext);
    });
});
