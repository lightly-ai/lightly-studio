<script lang="ts">
    import { clampBrushSize } from '#lib/contexts/brushSize.ts';
    import { useAnnotationLabelContext } from '#lib/contexts/SampleDetailsAnnotation.svelte.ts';
    import { useSampleDetailsToolbarContext } from '#lib/contexts/SampleDetailsToolbar.svelte.ts';
    import { useGlobalStorage } from '#lib/hooks/index.ts';
    import { useSettings } from '#lib/hooks/useSettings.ts';
    import { isInputElement } from '#lib/utils/isInputElement.ts';
    import Brush from '@lucide/svelte/icons/brush';
    import Eraser from '@lucide/svelte/icons/eraser';
    import { onDestroy, onMount } from 'svelte';
    import FinishAnnotationButton from '../FinishAnnotationButton/FinishAnnotationButton.svelte';
    import BrushSizeInput from './BrushSizeInput/BrushSizeInput.svelte';
    import { getWheelStep } from './brushSize';

    interface Props {
        collectionId: string;
        isPending?: boolean;
    }

    let { collectionId, isPending = false }: Props = $props();

    const {
        context: sampleDetailsToolbarContext,
        setBrushMode,
        setBrushSize
    } = useSampleDetailsToolbarContext();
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
            <div class="gap- flex items-center">
                <span class="w-16 text-sm text-muted-foreground"> Mode: </span>

                <div class="flex overflow-hidden rounded-lg border border-border">
                    <button
                        aria-label="Brush mode"
                        title={`Shortcut: ${($settingsStore.key_toolbar_brush || 'r').toUpperCase()}`}
                        class="
              flex h-9 w-12 items-center justify-center transition
              {sampleDetailsToolbarContext.brush.mode === 'brush'
                            ? 'bg-primary/20 text-primary'
                            : 'text-muted-foreground hover:bg-muted'}
            "
                        onclick={() => activateBrushMode('brush')}
                    >
                        <Brush class="h-4 w-4" />
                    </button>

                    <button
                        aria-label="Eraser mode"
                        title={`Shortcut: ${($settingsStore.key_toolbar_eraser || 'x').toUpperCase()}`}
                        class="
              flex h-9 w-12 items-center justify-center transition
              {sampleDetailsToolbarContext.brush.mode === 'eraser'
                            ? 'bg-primary/20 text-primary'
                            : 'text-muted-foreground hover:bg-muted'}
            "
                        onclick={() => activateBrushMode('eraser')}
                    >
                        <Eraser class="h-4 w-4" />
                    </button>
                </div>
            </div>

            <div class="pb-2 pt-2">
                <BrushSizeInput
                    size={sampleDetailsToolbarContext.brush.size}
                    onChange={applyBrushSize}
                />
            </div>
        </div>
        <div class="px-2 pb-2">
            <FinishAnnotationButton {isPending} />
        </div>
    </div>
</div>
