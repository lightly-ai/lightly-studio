<script lang="ts">
    import { Input } from '#lib/components/ui/input/index.ts';
    import { MAX_BRUSH_SIZE, MIN_BRUSH_SIZE, clampBrushSize } from '#lib/contexts/brushSize.ts';
    import { untrack } from 'svelte';
    import {
        SLIDER_STEPS,
        brushSizeToSliderPosition,
        parseBrushSize,
        sliderPositionToBrushSize
    } from '../brushSize';

    interface Props {
        size: number;
        onChange: (size: number) => void;
    }

    let { size, onChange }: Props = $props();

    const ARROW_STEP = 1;
    const SHIFT_ARROW_STEP = 10;
    const SLIDER_ARROW_DIRECTIONS: Partial<Record<string, number>> = {
        ArrowRight: 1,
        ArrowUp: 1,
        ArrowLeft: -1,
        ArrowDown: -1
    };

    let draft = $state('');
    $effect(() => {
        draft = String(size);
    });

    // Moved only when the size changes from outside, so the thumb does not jump while dragging.
    let sliderPosition = $state(0);
    $effect(() => {
        const positionSize = sliderPositionToBrushSize(untrack(() => sliderPosition));
        if (positionSize !== size) sliderPosition = brushSizeToSliderPosition(size);
    });

    const applySize = (nextSize: number) => {
        draft = String(nextSize);
        if (nextSize !== size) onChange(nextSize);
    };

    const applyDraft = () => {
        const parsedSize = parseBrushSize(draft);
        if (parsedSize === undefined) {
            draft = String(size);
            return;
        }
        applySize(parsedSize);
    };

    const getSteppedSize = (event: KeyboardEvent, baseSize: number, direction: number) => {
        const step = event.shiftKey ? SHIFT_ARROW_STEP : ARROW_STEP;
        return clampBrushSize(baseSize + direction * step);
    };

    const stepFieldSize = (event: KeyboardEvent, direction: number) => {
        event.preventDefault();
        applySize(getSteppedSize(event, parseBrushSize(draft) ?? size, direction));
    };

    const onFieldKeyDown = (event: KeyboardEvent) => {
        if (event.key === 'Enter') applyDraft();
        else if (event.key === 'ArrowUp') stepFieldSize(event, 1);
        else if (event.key === 'ArrowDown') stepFieldSize(event, -1);
    };

    // Arrow keys step the diameter in px, because one step of the log scale can keep the same size.
    const onSliderKeyDown = (event: KeyboardEvent) => {
        const direction = SLIDER_ARROW_DIRECTIONS[event.key];
        if (direction === undefined) return;
        event.preventDefault();
        const nextSize = getSteppedSize(event, size, direction);
        sliderPosition = brushSizeToSliderPosition(nextSize);
        applySize(nextSize);
    };

    const onSliderInput = (event: Event & { currentTarget: HTMLInputElement }) => {
        sliderPosition = Number(event.currentTarget.value);
        applySize(sliderPositionToBrushSize(sliderPosition));
    };
</script>

<div class="flex w-full flex-col gap-2">
    <div class="flex items-center">
        <span class="w-16 text-sm text-muted-foreground"> Size: </span>
        <Input
            type="number"
            min={MIN_BRUSH_SIZE}
            max={MAX_BRUSH_SIZE}
            step="1"
            inputmode="numeric"
            aria-label="Brush size in pixels"
            value={draft}
            oninput={(event) => (draft = event.currentTarget.value)}
            onkeydown={onFieldKeyDown}
            onblur={applyDraft}
            class="h-8 w-16 px-1 py-1 text-right [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none"
            wrapperClass="w-auto"
        />
        <span class="ml-1 text-sm text-muted-foreground">px</span>
    </div>
    <input
        type="range"
        min="0"
        max={SLIDER_STEPS}
        step="1"
        aria-label="Brush size"
        aria-valuetext={`${size} px`}
        value={sliderPosition}
        oninput={onSliderInput}
        onkeydown={onSliderKeyDown}
        class="w-full accent-primary"
    />
</div>
