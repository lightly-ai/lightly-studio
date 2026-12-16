<script lang="ts">
    import type { SlotProps } from '$lib/extensions';

    const { file }: SlotProps['sample.details.batch-file-status'] = $props();
</script>

<span data-testid="fake-file-status-item">{file?.sample_id ?? 'loading'}</span>
