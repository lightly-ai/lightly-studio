import { fireEvent, render, screen } from '@testing-library/svelte';
import { tick } from 'svelte';
import { describe, expect, it, vi } from 'vitest';
import type { PolygonPoint } from '#lib/utils/index.ts';
import MaskPolygonDrawer from './MaskPolygonDrawer.svelte';
import { clickPolygonPoint } from './MaskPolygonDrawer.testHelpers';

const P1: PolygonPoint = [10, 10];
const P2: PolygonPoint = [50, 10];
const P3: PolygonPoint = [50, 50];

const createProps = () => ({
    sample: { width: 100, height: 100 },
    sampleId: 'sample-1',
    targetAnnotationId: 'mask-1' as string | null,
    scale: 1,
    strokeColor: 'rgb(1, 2, 3)',
    fillColor: 'rgba(1, 2, 3, 0.25)',
    isPanning: false,
    onStart: vi.fn(),
    onComplete: vi.fn(),
    onCancel: vi.fn()
});

const click = (point: PolygonPoint) => clickPolygonPoint(screen.getByRole('button'), point);
const pressKey = (key: string) => fireEvent.keyDown(window, { key });
const queryDraft = () => screen.queryByTestId('polygon-draft-preview');

describe('MaskPolygonDrawer', () => {
    it('clicks build a draft and a click on the first vertex completes it', async () => {
        const props = createProps();
        render(MaskPolygonDrawer, props);

        [P1, P2, P3].forEach(click);
        await tick();
        expect(props.onStart).toHaveBeenCalledOnce();
        expect(queryDraft()).toBeInTheDocument();

        click(P1);
        await tick();

        expect(props.onComplete).toHaveBeenCalledExactlyOnceWith([P1, P2, P3]);
        expect(queryDraft()).not.toBeInTheDocument();
    });

    it('Enter completes the draft only with three vertices', () => {
        const props = createProps();
        render(MaskPolygonDrawer, props);

        [P1, P2].forEach(click);
        pressKey('Enter');
        expect(props.onComplete).not.toHaveBeenCalled();

        click(P3);
        pressKey('Enter');
        expect(props.onComplete).toHaveBeenCalledExactlyOnceWith([P1, P2, P3]);
    });

    it('Backspace removes the last vertex and Escape cancels the draft', async () => {
        const props = createProps();
        render(MaskPolygonDrawer, props);

        [P1, P2, P3].forEach(click);
        pressKey('Backspace');
        pressKey('Enter');
        expect(props.onComplete).not.toHaveBeenCalled();

        pressKey('Escape');
        await tick();
        expect(queryDraft()).not.toBeInTheDocument();
        expect(props.onCancel).toHaveBeenCalledOnce();
    });

    it('does not start a draft when canStart returns false', async () => {
        const props = { ...createProps(), canStart: () => false };
        render(MaskPolygonDrawer, props);

        click(P1);
        await tick();

        expect(props.onStart).not.toHaveBeenCalled();
        expect(queryDraft()).not.toBeInTheDocument();
    });

    it('keeps the draft for the same mask and cancels it for another mask', async () => {
        const props = createProps();
        const { rerender } = render(MaskPolygonDrawer, props);
        [P1, P2].forEach(click);

        await rerender({ ...props, fillColor: 'rgba(4, 5, 6, 0.25)' });
        expect(queryDraft()).toBeInTheDocument();

        await rerender({ ...props, targetAnnotationId: 'mask-2' });
        expect(queryDraft()).not.toBeInTheDocument();
        expect(props.onCancel).toHaveBeenCalledOnce();
    });
});
