<script lang="ts">
    import { clampBrushSize } from '$lib/contexts/brushSize';
    import { useAnnotationLabelContext } from '$lib/contexts/SampleDetailsAnnotation.svelte';
    import { useSampleDetailsToolbarContext } from '$lib/contexts/SampleDetailsToolbar.svelte';
    import { useGlobalStorage } from '$lib/hooks';
    import { useSettings } from '$lib/hooks/useSettings';
    import { isInputElement } from '$lib/utils/isInputElement';
    import Brush from '@lucide/svelte/icons/brush';
    import Eraser from '@lucide/svelte/icons/eraser';
    import PenLine from '@lucide/svelte/icons/pen-line';
    import Pentagon from '@lucide/svelte/icons/pentagon';
    import { onDestroy, onMount } from 'svelte';
    import FinishAnnotationButton from '../FinishAnnotationButton/FinishAnnotationButton.svelte';
    import BrushOptionButton from './BrushOptionButton/BrushOptionButton.svelte';
    import BrushSizeInput from './BrushSizeInput/BrushSizeInput.svelte';
    import { getWheelStep } from './brushSize';

    interface Props {
        collectionId: string;
    }

    let { collectionId }: Props = $props();

    const {
        context: sampleDetailsToolbarContext,
        setBrushMode,
        setBrushShape,
        setBrushSize
    } = useSampleDetailsToolbarContext();
    const isFreehand = $derived(sampleDetailsToolbarContext.brush.shape === 'freehand');
    const { settingsStore } = useSettings();
    const { updateLastAnnotationBrushDiameter } = useGlobalStorage();

    const applyBrushSize = (size: number) => {
        setBrushSize(size);
        updateLastAnnotationBrushDiameter(collectionId, size);
    };

    const activateBrushMode = (mode: 'brush' | 'eraser') => {
        setBrushMode(mode);
    };

    const { setIsChangingBrushSize } = useAnnotationLabelContext();

    const normalizeShortcut = (key: string): string => (key.length === 1 ? key.toLowerCase() : key);

    const onKeyDown = (event: KeyboardEvent) => {
        const target = event.target as HTMLElement;
        if (target?.isContentEditable || isInputElement(target)) return;

        const key = normalizeShortcut(event.key);
        const brushShortcut = normalizeShortcut($settingsStore.key_toolbar_brush || 'r');
        const eraserShortcut = normalizeShortcut($settingsStore.key_toolbar_eraser || 'x');

        if (key === brushShortcut) {
            event.preventDefault();
            activateBrushMode('brush');
        } else if (key === eraserShortcut) {
            event.preventDefault();
            activateBrushMode('eraser');
        }
    };

    let onWheelTimeout: ReturnType<typeof setTimeout> | undefined;

    const onWheel = (event: WheelEvent) => {
        const target = event.target as HTMLElement;

        if (target?.isContentEditable || isInputElement(target)) return;
        if (!event.altKey) return;
        if (event.deltaY === 0) return;
        if (!isFreehand) return;

        clearTimeout(onWheelTimeout);
        setIsChangingBrushSize(true);

        const size = sampleDetailsToolbarContext.brush.size;
        const direction = event.deltaY < 0 ? 1 : -1;
        const nextSize = clampBrushSize(size + direction * getWheelStep(size));

        if (nextSize !== size) {
            event.preventDefault();
            applyBrushSize(nextSize);
        }

        // Prevent enabling zoom immediately
        onWheelTimeout = setTimeout(() => setIsChangingBrushSize(false), 100);
    };

    onMount(() => {
        window.addEventListener('keydown', onKeyDown);
        // Use capture so wheel updates still work if inner components stop propagation.
        window.addEventListener('wheel', onWheel, { passive: false, capture: true });
    });

    onDestroy(() => {
        window.removeEventListener('keydown', onKeyDown);
        window.removeEventListener('wheel', onWheel, { capture: true });
    });
</script>

<div class="absolute bottom-11 w-full">
    <div
        data-testid="brush-tool-popup"
        class="
      pointer-events-auto
      flex
      w-full
      select-none
      flex-col
      items-stretch
      gap-1
      rounded-lg
      bg-muted
      shadow-md
    "
    >
        <div class="px-2 py-2 text-left">
            <h3 class="text-sm font-semibold text-foreground">Mask brush</h3>
        </div>

        <div class="px-2">
            <div class="flex items-center">
                <span class="w-16 text-sm text-muted-foreground"> Mode: </span>

                <div class="flex overflow-hidden rounded-lg border border-border">
                    <BrushOptionButton
                        label="Brush mode"
                        title={`Shortcut: ${($settingsStore.key_toolbar_brush || 'r').toUpperCase()}`}
                        isActive={sampleDetailsToolbarContext.brush.mode === 'brush'}
                        onclick={() => activateBrushMode('brush')}
                    >
                        <Brush class="h-4 w-4" />
                    </BrushOptionButton>
                    <BrushOptionButton
                        label="Eraser mode"
                        title={`Shortcut: ${($settingsStore.key_toolbar_eraser || 'x').toUpperCase()}`}
                        isActive={sampleDetailsToolbarContext.brush.mode === 'eraser'}
                        onclick={() => activateBrushMode('eraser')}
                    >
                        <Eraser class="h-4 w-4" />
                    </BrushOptionButton>
                </div>
            </div>

            <div class="flex items-center pb-2 pt-2">
                <span class="w-16 text-sm text-muted-foreground"> Shape: </span>

                <div class="flex overflow-hidden rounded-lg border border-border">
                    <BrushOptionButton
                        label="Freehand shape"
                        title="Paint with the brush"
                        isActive={isFreehand}
                        onclick={() => setBrushShape('freehand')}
                    >
                        <PenLine class="h-4 w-4" />
                    </BrushOptionButton>
                    <BrushOptionButton
                        label="Polygon shape"
                        title="Click to add points or drag to trace. Click the first point or press Enter to close."
                        isActive={!isFreehand}
                        onclick={() => setBrushShape('polygon')}
                    >
                        <Pentagon class="h-4 w-4" />
                    </BrushOptionButton>
                </div>
            </div>

            {#if isFreehand}
                <div class="pb-2">
                    <BrushSizeInput
                        size={sampleDetailsToolbarContext.brush.size}
                        onChange={applyBrushSize}
                    />
                </div>
            {/if}
        </div>
        <div class="px-2 pb-2">
            <FinishAnnotationButton />
        </div>
    </div>
</div>
