import { writable } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ANNOTATION_LEVEL, type PolygonSelection } from '#lib/utils/index.ts';
import { usePolygonEscapeKey } from './usePolygonEscapeKey';

const { labelContext } = vi.hoisted(() => ({
    labelContext: { isOnAnnotationDetailsView: false }
}));

const showAnnotationCardStore = writable(true);

vi.mock('#lib/contexts/SampleDetailsAnnotation.svelte.ts', () => ({
    useAnnotationLabelContext: () => ({ context: labelContext })
}));

vi.mock('#lib/hooks/useSettings.ts', () => ({
    useSettings: () => ({ showAnnotationCardStore })
}));

const VERTEX_FROM_PART: PolygonSelection = {
    level: 'vertex',
    partIndex: 1,
    vertexIndex: 0,
    fromPart: true
};

const setUp = (selection: PolygonSelection) => {
    const select = vi.fn();
    const { handleKeyDown } = usePolygonEscapeKey({ getSelection: () => selection, select });
    return { select, handleKeyDown };
};

const escape = (init: KeyboardEventInit = {}) =>
    new KeyboardEvent('keydown', { key: 'Escape', ...init });

describe('usePolygonEscapeKey', () => {
    beforeEach(() => {
        labelContext.isOnAnnotationDetailsView = true;
        showAnnotationCardStore.set(true);
    });

    it('steps a vertex selected from its part up to the part', () => {
        const { select, handleKeyDown } = setUp(VERTEX_FROM_PART);

        expect(handleKeyDown(escape())).toBe(true);

        expect(select).toHaveBeenCalledWith({ level: 'part', partIndex: 1 });
    });

    it('uses a held Escape without stepping up again', () => {
        const { select, handleKeyDown } = setUp(VERTEX_FROM_PART);

        expect(handleKeyDown(escape({ repeat: true }))).toBe(true);

        expect(select).not.toHaveBeenCalled();
    });

    it('does not use Escape at the annotation level, or other keys', () => {
        const { select, handleKeyDown } = setUp(ANNOTATION_LEVEL);
        const other = setUp(VERTEX_FROM_PART);

        expect(handleKeyDown(escape())).toBe(false);
        expect(other.handleKeyDown(new KeyboardEvent('keydown', { key: 'a' }))).toBe(false);

        expect(select).not.toHaveBeenCalled();
        expect(other.select).not.toHaveBeenCalled();
    });

    it('leaves Escape to the annotation card in the sample view', () => {
        labelContext.isOnAnnotationDetailsView = false;
        const { select, handleKeyDown } = setUp(VERTEX_FROM_PART);

        expect(handleKeyDown(escape())).toBe(false);

        expect(select).not.toHaveBeenCalled();
    });

    it('steps up in the sample view when the annotation card is hidden', () => {
        labelContext.isOnAnnotationDetailsView = false;
        showAnnotationCardStore.set(false);
        const { select, handleKeyDown } = setUp(VERTEX_FROM_PART);

        expect(handleKeyDown(escape())).toBe(true);

        expect(select).toHaveBeenCalledWith({ level: 'part', partIndex: 1 });
    });
});
