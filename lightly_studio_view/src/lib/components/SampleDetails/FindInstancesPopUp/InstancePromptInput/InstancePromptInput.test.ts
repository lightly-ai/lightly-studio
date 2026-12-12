import { fireEvent, render, screen } from '@testing-library/svelte';
import type { ComponentProps } from 'svelte';
import { describe, expect, it, vi } from 'vitest';
import InstancePromptInput from './InstancePromptInput.svelte';

type Instances = ComponentProps<typeof InstancePromptInput>['instances'];

const makeInstances = (canGenerate: boolean) => ({
    canGenerate,
    predictions: [],
    isGenerating: false,
    generate: vi.fn()
});

const defaultProps = {
    prompt: 'cars',
    onPromptChange: vi.fn(),
    isDrawingBox: false,
    onDrawBoxChange: vi.fn()
};

const renderInput = (instances: ReturnType<typeof makeInstances>) =>
    render(InstancePromptInput, {
        props: {
            ...defaultProps,
            instances: instances as unknown as Instances
        }
    });

describe('InstancePromptInput', () => {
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

    it('offers drawing instructions and a way to cancel setting the search area', async () => {
        const instances = makeInstances(true) as unknown as Instances;
        const props = { ...defaultProps, instances };
        const { rerender } = render(InstancePromptInput, { props });
        await fireEvent.click(screen.getByRole('button', { name: 'Set search area' }));
        expect(props.onDrawBoxChange).toHaveBeenCalledWith(true);
        await rerender({ ...props, isDrawingBox: true });
        expect(screen.getByText('Drag over the area to search.')).toBeVisible();
        await fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
        expect(props.onDrawBoxChange).toHaveBeenLastCalledWith(false);
        expect(instances.generate).not.toHaveBeenCalled();
    });

    it('lets the user clear an existing search area', async () => {
        const setSearchArea = vi.fn();
        const instances = {
            ...makeInstances(true),
            searchArea: { x: 0.1, y: 0.2, width: 0.5, height: 0.5 },
            setSearchArea
        };
        renderInput(instances);
        expect(screen.getByRole('button', { name: 'Change search area' })).toBeVisible();
        await fireEvent.click(screen.getByRole('button', { name: 'Clear area' }));
        expect(setSearchArea).toHaveBeenCalledWith(null);
        expect(instances.generate).not.toHaveBeenCalled();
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
});
