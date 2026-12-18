<script lang="ts">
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
    // svelte-ignore state_referenced_locally
    params.onReady?.(keyboardMove);
</script>
