import { render, fireEvent, getByLabelText, queryByLabelText } from '@testing-library/svelte';
import { writable } from 'svelte/store';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import BrushTool from './BrushToolPopUp.svelte';
import type { BrushMode, BrushShape } from '$lib/contexts/SampleDetailsToolbar.svelte';

let mockContext: {
    brush: {
        mode: BrushMode;
        shape: BrushShape;
        size: number;
    };
};

const mockAnnotationLabelContext = {
    annotationLabel: null as string | null,
    annotationId: null as string | null,
    lastCreatedAnnotationId: null as string | null,
    isDrawing: false,
    isErasing: false,
    isChangingBrushSize: false,
    isOnAnnotationDetailsView: false
};

const settingsStore = writable({
    key_toolbar_brush: 'r',
    key_toolbar_eraser: 'x'
});

vi.mock('$lib/hooks/useSettings', () => ({
    useSettings: () => ({
        settingsStore
    })
}));

const mockUpdateLastAnnotationBrushDiameter = vi.fn();

vi.mock('$lib/hooks/useGlobalStorage', () => ({
    useGlobalStorage: () => ({
        updateLastAnnotationBrushDiameter: mockUpdateLastAnnotationBrushDiameter
    })
}));

vi.mock('$lib/contexts/SampleDetailsToolbar.svelte', async (importOriginal) => {
    const original = await importOriginal<object>();
    return {
        ...original,
        useSampleDetailsToolbarContext: () => ({
            context: mockContext,
            setBrushMode: (value: BrushMode) => {
                mockContext.brush.mode = value;
            },
            setBrushShape: (value: BrushShape) => {
                mockContext.brush.shape = value;
            },
            setBrushSize: (value: number) => {
                mockContext.brush.size = value;
            }
        })
    };
});

vi.mock('$lib/contexts/SampleDetailsAnnotation.svelte', () => ({
    useAnnotationLabelContext: () => ({
        context: mockAnnotationLabelContext,
        setAnnotationId(id: string | null) {
            mockAnnotationLabelContext.annotationId = id;
        },
        setLastCreatedAnnotationId(id: string | null) {
            mockAnnotationLabelContext.lastCreatedAnnotationId = id;
        },
        setIsChangingBrushSize(value: boolean) {
            mockAnnotationLabelContext.isChangingBrushSize = value;
        }
    })
}));

const defaultProps = { collectionId: 'collection-1' };

describe('BrushTool component', () => {
    beforeEach(() => {
        mockContext = {
            brush: {
                mode: 'brush',
                shape: 'freehand',
                size: 10
            }
        };
        mockUpdateLastAnnotationBrushDiameter.mockClear();
        mockAnnotationLabelContext.annotationId = null;
        mockAnnotationLabelContext.isDrawing = false;
        mockAnnotationLabelContext.lastCreatedAnnotationId = null;
        mockAnnotationLabelContext.isChangingBrushSize = false;
        mockAnnotationLabelContext.isOnAnnotationDetailsView = false;
    });

    it('switches to eraser mode when eraser button is clicked', async () => {
        const { container } = render(BrushTool, { props: defaultProps });

        const eraserButton = getByLabelText(container, 'Eraser mode');

        await fireEvent.click(eraserButton);

        expect(mockContext.brush.mode).toBe('eraser');
    });

    it('switches back to brush mode when brush button is clicked', async () => {
        const { container } = render(BrushTool, { props: defaultProps });

        const brushButton = getByLabelText(container, 'Brush mode');

        await fireEvent.click(brushButton);

        expect(mockContext.brush.mode).toBe('brush');
    });

    it('switches to the polygon shape when the polygon button is clicked', async () => {
        const { getByLabelText } = render(BrushTool, { props: defaultProps });

        await fireEvent.click(getByLabelText('Polygon shape'));

        expect(mockContext.brush.shape).toBe('polygon');
    });

    it('hides the brush size and ignores Alt scrolling in the polygon shape', async () => {
        mockContext.brush.shape = 'polygon';
        const { queryByRole, getByLabelText } = render(BrushTool, { props: defaultProps });

        await fireEvent.wheel(window, { deltaY: -100, altKey: true });

        expect(queryByRole('slider')).not.toBeInTheDocument();
        expect(getByLabelText('Polygon shape')).toHaveAttribute('aria-pressed', 'true');
        expect(mockContext.brush.size).toBe(10);
    });

    it('updates and saves brush size when slider changes', async () => {
        const { getByRole } = render(BrushTool, { props: defaultProps });

        await fireEvent.input(getByRole('slider'), { target: { value: '1000' } });

        expect(mockContext.brush.size).toBe(500);
        expect(mockUpdateLastAnnotationBrushDiameter).toHaveBeenCalledWith('collection-1', 500);
    });

    it('updates and saves brush size when a size is typed', async () => {
        const { getByLabelText } = render(BrushTool, { props: defaultProps });
        const field = getByLabelText('Brush size in pixels');

        await fireEvent.input(field, { target: { value: '37' } });
        await fireEvent.keyDown(field, { key: 'Enter' });

        expect(mockContext.brush.size).toBe(37);
        expect(mockUpdateLastAnnotationBrushDiameter).toHaveBeenCalledWith('collection-1', 37);
    });

    it('does not switch mode when typing a shortcut key in the size field', async () => {
        const { getByLabelText } = render(BrushTool, { props: defaultProps });

        await fireEvent.keyDown(getByLabelText('Brush size in pixels'), { key: 'x' });

        expect(mockContext.brush.mode).toBe('brush');
    });

    it('steps by about 10% when pressing Alt and scrolling', async () => {
        mockContext.brush.size = 100;
        render(BrushTool, { props: defaultProps });

        await fireEvent.wheel(window, { deltaY: -100, altKey: true });
        expect(mockContext.brush.size).toBe(110);
        expect(mockUpdateLastAnnotationBrushDiameter).toHaveBeenCalledWith('collection-1', 110);

        mockContext.brush.size = 100;
        await fireEvent.wheel(window, { deltaY: 100, altKey: true });
        expect(mockContext.brush.size).toBe(90);
    });

    it('increases brush size when pressing Alt and scrolling up', async () => {
        render(BrushTool, { props: defaultProps });

        await fireEvent.wheel(window, { deltaY: -100, altKey: true });

        expect(mockContext.brush.size).toBe(11);
    });

    it('decreases brush size when pressing Alt and scrolling down', async () => {
        render(BrushTool, { props: defaultProps });

        await fireEvent.wheel(window, { deltaY: 100, altKey: true });

        expect(mockContext.brush.size).toBe(9);
    });

    it('does not update brush size when pressing Alt and scrolling horizontally', async () => {
        render(BrushTool, { props: defaultProps });

        await fireEvent.wheel(window, { deltaX: 100, deltaY: 0, altKey: true });

        expect(mockContext.brush.size).toBe(10);
        expect(mockAnnotationLabelContext.isChangingBrushSize).toBe(false);
    });

    it('updates brush size when pressing Alt and scrolling outside the popup', async () => {
        render(BrushTool, { props: defaultProps });

        await fireEvent.wheel(document.body, { deltaY: -100, altKey: true });

        expect(mockContext.brush.size).toBe(11);
    });

    it('toggles changing brush size flag while handling Alt + wheel', async () => {
        vi.useFakeTimers();
        try {
            render(BrushTool, { props: defaultProps });

            await fireEvent.wheel(window, { deltaY: -100, altKey: true });
            expect(mockAnnotationLabelContext.isChangingBrushSize).toBe(true);

            vi.advanceTimersByTime(100);
            expect(mockAnnotationLabelContext.isChangingBrushSize).toBe(false);
        } finally {
            vi.useRealTimers();
        }
    });

    it('keeps brush size within min/max bounds when pressing Alt and scrolling', async () => {
        render(BrushTool, { props: defaultProps });

        mockContext.brush.size = 1;
        await fireEvent.wheel(window, { deltaY: 100, altKey: true });
        expect(mockContext.brush.size).toBe(1);

        mockContext.brush.size = 500;
        await fireEvent.wheel(window, { deltaY: -100, altKey: true });
        expect(mockContext.brush.size).toBe(500);
    });

    it('does not update brush size when Alt is not pressed', async () => {
        render(BrushTool, { props: defaultProps });

        await fireEvent.wheel(window, { deltaY: -100 });

        expect(mockContext.brush.size).toBe(10);
    });

    it('does not update brush size when wheel target is an input element', async () => {
        const { getByRole } = render(BrushTool, { props: defaultProps });
        const slider = getByRole('slider');

        await fireEvent.wheel(slider, { deltaY: -100, altKey: true });

        expect(mockContext.brush.size).toBe(10);
    });

    it('switches to eraser mode when eraser shortcut is pressed', async () => {
        render(BrushTool, { props: defaultProps });

        await fireEvent.keyDown(window, { key: 'x' });

        expect(mockContext.brush.mode).toBe('eraser');
    });

    it('switches to brush mode when brush shortcut is pressed', async () => {
        mockContext.brush.mode = 'eraser';
        render(BrushTool, { props: defaultProps });

        await fireEvent.keyDown(window, { key: 'r' });

        expect(mockContext.brush.mode).toBe('brush');
    });

    it('completes the editing by click', async () => {
        mockAnnotationLabelContext.annotationId = 'annotation-1';
        const { container } = render(BrushTool, { props: defaultProps });

        const finishButton = getByLabelText(container, 'Done');
        expect(finishButton).toBeEnabled();

        await fireEvent.click(finishButton);

        expect(mockAnnotationLabelContext.annotationId).toBeNull();
        expect(mockAnnotationLabelContext.lastCreatedAnnotationId).toBeNull();
    });

    it('disables the Done button when no annotation is active', () => {
        const { container } = render(BrushTool, { props: defaultProps });

        const finishButton = getByLabelText(container, 'Done');

        expect(finishButton).toBeDisabled();
    });

    it('disables Done while drawing', () => {
        mockAnnotationLabelContext.annotationId = 'annotation-1';
        mockAnnotationLabelContext.isDrawing = true;
        const view = render(BrushTool, { props: defaultProps });
        expect(view.getByRole('button', { name: 'Done' })).toBeDisabled();
    });

    it('hides the Done button on annotation details view', async () => {
        mockAnnotationLabelContext.isOnAnnotationDetailsView = true;
        const { container } = render(BrushTool, { props: defaultProps });

        const finishButton = queryByLabelText(container, 'Done');

        expect(finishButton).toBeNull();
    });
});
