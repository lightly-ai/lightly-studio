import { fireEvent, render, screen } from '@testing-library/svelte';
import type { ComponentProps } from 'svelte';
import { describe, expect, it, vi } from 'vitest';
import InstancePromptInput from './InstancePromptInput.svelte';

type Instances = ComponentProps<typeof InstancePromptInput>['instances'];

const makeInstances = (canGenerate: boolean, boxes: Instances['boxes'] = []) => ({
    canGenerate,
    predictions: [],
    boxes,
    isGenerating: false,
    isSaving: false,
    removeBox: vi.fn(),
    clearBoxes: vi.fn(),
    generate: vi.fn()
});

const defaultProps = {
    prompt: 'cars',
    onPromptChange: vi.fn(),
    isDrawingBox: false,
    onDrawBoxChange: vi.fn()
};

const renderInput = (
    instances: ReturnType<typeof makeInstances>,
    props: Partial<ComponentProps<typeof InstancePromptInput>> = {}
) =>
    render(InstancePromptInput, {
        props: {
            ...defaultProps,
            ...props,
            instances: instances as unknown as Instances
        }
    });

describe('InstancePromptInput', () => {
    it('focuses the prompt only when asked to', () => {
        const onAutofocus = vi.fn();
        const { unmount } = renderInput(makeInstances(true), { autofocus: true, onAutofocus });
        expect(screen.getByLabelText('What do you want to find?')).toHaveFocus();
        expect(onAutofocus).toHaveBeenCalledOnce();
        unmount();

        renderInput(makeInstances(true), { autofocus: false });
        expect(screen.getByLabelText('What do you want to find?')).not.toHaveFocus();
    });

    it('finds instances on Enter but not while an input method composes', async () => {
        const instances = makeInstances(true);
        renderInput(instances);
        const input = screen.getByLabelText('What do you want to find?');

        await fireEvent.keyDown(input, { key: 'Enter', isComposing: true });
        await fireEvent.keyDown(input, { key: 'Enter', keyCode: 229 });
        expect(instances.generate).not.toHaveBeenCalled();

        await fireEvent.keyDown(input, { key: 'Enter' });
        expect(instances.generate).toHaveBeenCalledOnce();
    });

    it('blocks finding instances when the hook cannot generate', async () => {
        const instances = makeInstances(false);
        renderInput(instances);

        await fireEvent.keyDown(screen.getByLabelText('What do you want to find?'), {
            key: 'Enter'
        });
        expect(instances.generate).not.toHaveBeenCalled();
        expect(screen.getByRole('button', { name: 'Find' })).toBeDisabled();
    });

    it('removes the example box of a chip and clears all boxes', async () => {
        const boxes = [
            { x: 0, y: 0, width: 0.1, height: 0.1 },
            { x: 0.5, y: 0.5, width: 0.1, height: 0.1 }
        ];
        const instances = makeInstances(true, boxes);
        renderInput(instances);

        await fireEvent.click(screen.getByRole('button', { name: 'Remove example 2' }));
        expect(instances.removeBox).toHaveBeenCalledWith(boxes[1]);
        await fireEvent.click(screen.getByRole('button', { name: 'Clear all' }));
        expect(instances.clearBoxes).toHaveBeenCalledOnce();
    });
});
