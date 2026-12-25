<script lang="ts">
    import { untrack } from 'svelte';
    import { useKeyboardMove } from './useKeyboardMove.svelte';
    let params: Parameters<typeof useKeyboardMove>[0] & {
        onReady?: (keyboardMove: ReturnType<typeof useKeyboardMove>) => void;
    } = $props();
    const keyboardMove = useKeyboardMove({
        onTransformEnd: (object, snapshot) => params.onTransformEnd?.(object, snapshot),
        onTransformPreview: (object) => params.onTransformPreview?.(object),
        onInteractionStart: () => params.onInteractionStart?.(),
        isActive: () => params.isActive(),
        isPointerDragging: () => params.isPointerDragging()
    });
    untrack(() => params.onReady?.(keyboardMove));
</script>
