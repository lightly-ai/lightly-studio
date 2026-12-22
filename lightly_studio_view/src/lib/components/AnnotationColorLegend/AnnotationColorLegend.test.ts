import { useCustomLabelColors } from '#lib/hooks/useCustomLabelColors.ts';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { afterEach, describe, expect, it, vi } from 'vitest';
import AnnotationColorLegend from './AnnotationColorLegend.svelte';

vi.mock('#lib/hooks/useSaveAnnotationClassColor/useSaveAnnotationClassColor.svelte.ts', () => ({
    useSaveAnnotationClassColor: () => ({ saveClassColor: vi.fn().mockResolvedValue(undefined) })
}));

const auth = vi.hoisted(() => ({ role: undefined as string | undefined }));
vi.mock('#lib/hooks/useAuth/useAuth.ts', () => ({
    default: () => ({
        user: auth.role ? { role: auth.role, email: `${auth.role}@example.com` } : undefined,
        isAuthenticated: !!auth.role
    })
}));

const defaultProps = {
    labelName: 'cat',
    className: 'size-4',
    selected: false
};

afterEach(() => {
    useCustomLabelColors().clearCustomColors();
    auth.role = undefined;
});

describe('AnnotationColorLegend', () => {
    it('leaves no color override behind when a preview is cancelled', async () => {
        const { getCustomColor } = useCustomLabelColors();
        render(AnnotationColorLegend, { props: defaultProps });

        await fireEvent.click(screen.getByRole('button'));
        await fireEvent.click(screen.getByTitle('#0000ff'));
        await waitFor(() => expect(getCustomColor(defaultProps.labelName)?.color).toBe('#0000ff'));

        await fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));

        expect(getCustomColor(defaultProps.labelName)).toBeUndefined();
    });

    it('keeps full opacity when Apply is clicked without changes', async () => {
        const { getCustomColor } = useCustomLabelColors();
        render(AnnotationColorLegend, { props: defaultProps });

        await fireEvent.click(screen.getByRole('button', { name: 'Change the color of cat' }));
        await fireEvent.click(screen.getByRole('button', { name: 'Apply' }));

        expect(getCustomColor(defaultProps.labelName)?.alpha).toBe(1);
    });

    it('keeps the selected swatch background when Apply is clicked without changes', async () => {
        render(AnnotationColorLegend, { props: { ...defaultProps, selected: true } });
        const swatch = screen.getByRole('button', { name: 'Change the color of cat' })
            .firstElementChild as HTMLElement;
        const backgroundBefore = swatch.style.backgroundColor;

        await fireEvent.click(screen.getByRole('button', { name: 'Change the color of cat' }));
        await fireEvent.click(screen.getByRole('button', { name: 'Apply' }));

        expect(swatch.style.backgroundColor).toBe(backgroundBefore);
    });

    it('names the picker button after the class', () => {
        render(AnnotationColorLegend, { props: defaultProps });

        expect(screen.getByRole('button', { name: 'Change the color of cat' })).toBeInTheDocument();
    });

    it.each([
        ['viewer', false],
        ['labeler', false],
        ['editor', true]
    ])('offers the color picker to %s: %s', (role, shown) => {
        auth.role = role;
        render(AnnotationColorLegend, { props: { ...defaultProps, testId: 'legend' } });

        expect(screen.getByTestId('legend')).toBeInTheDocument();
        expect(screen.queryByRole('button', { name: 'Change the color of cat' }) !== null).toBe(
            shown
        );
    });
});
