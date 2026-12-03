<script lang="ts">
    import { useKeyboardMove } from './useKeyboardMove.svelte';
    let params: Parameters<typeof useKeyboardMove>[0] = $props();
    useKeyboardMove({
        onTransformEnd: (object, snapshot) => params.onTransformEnd?.(object, snapshot),
        onTransformPreview: (object) => params.onTransformPreview?.(object),
        onInteractionStart: () => params.onInteractionStart?.(),
        isActive: () => params.isActive()
    });
</script>
