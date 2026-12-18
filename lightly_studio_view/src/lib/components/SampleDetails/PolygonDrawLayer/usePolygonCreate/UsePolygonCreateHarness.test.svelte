<script lang="ts">
    import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
    import type { PendingChange } from '../../pendingChange';
    import { usePolygonCreate } from './usePolygonCreate.svelte';

    interface Props {
        sampleId: string;
        annotations: AnnotationView[];
        refetch: () => void;
        onPendingChange?: (change: PendingChange) => void;
        onReady: (result: ReturnType<typeof usePolygonCreate>) => void;
    }

    let { sampleId, annotations, refetch, onPendingChange, onReady }: Props = $props();

    const polygonCreate = usePolygonCreate({
        getSampleId: () => sampleId,
        getCollectionId: () => 'collection-1',
        getAnnotations: () => annotations,
        refetch: () => refetch(),
        onPendingChange: (change) => onPendingChange?.(change)
    });

    $effect(() => onReady(polygonCreate));
</script>
