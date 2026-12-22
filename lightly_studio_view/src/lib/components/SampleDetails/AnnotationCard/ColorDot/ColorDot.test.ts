import { render, screen } from '@testing-library/svelte';
import { afterEach, describe, expect, it } from 'vitest';
import { useCustomLabelColors } from '#lib/hooks/useCustomLabelColors.ts';
import { useCustomSourceColors } from '#lib/hooks/useCustomSourceColors/index.ts';
import { ColorDot } from '#lib/extensions/index.ts';

const RED = '#ff0000';
const BLUE = '#0000ff';

const defaultProps = { label: 'gt', testId: 'dot' };

const dotColor = () => screen.getByTestId('dot').style.backgroundColor;

describe('ColorDot', () => {
    afterEach(() => {
        useCustomLabelColors().clearCustomColors();
        useCustomSourceColors().clearCustomColors();
    });

    it('shows the custom class color of a class', () => {
        useCustomLabelColors().setCustomColor('gt', BLUE);

        render(ColorDot, { props: defaultProps });

        expect(dotColor()).toBe('rgb(0, 0, 255)');
    });

    it('shows the custom source color of a source, not the color of a class with its name', () => {
        useCustomSourceColors().setCustomColor('gt', RED);
        useCustomLabelColors().setCustomColor('gt', BLUE);

        render(ColorDot, { props: { ...defaultProps, kind: 'source' } });

        expect(dotColor()).toBe('rgb(255, 0, 0)');
    });

    it('shows the color as the outline of a box', () => {
        useCustomLabelColors().setCustomColor('gt', BLUE);

        render(ColorDot, { props: { ...defaultProps, shape: 'box' } });

        expect(screen.getByTestId('dot').style.borderColor).toBe('rgb(0, 0, 255)');
        expect(dotColor()).toBe('');
    });

    it('keeps the custom alpha, like the canvas', () => {
        useCustomLabelColors().setCustomColor('gt', BLUE, 0.5);

        render(ColorDot, { props: defaultProps });

        expect(dotColor()).toBe('rgba(0, 0, 255, 0.5)');
    });
});
