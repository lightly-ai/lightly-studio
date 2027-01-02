<script lang="ts">
    import type { SequenceWorkspaceProps } from '#lib/extensions/index.ts';

    const { sequenceId, currentTick, isEditing, ticks, onSelectTick }: SequenceWorkspaceProps =
        $props();
</script>

{#if sequenceId !== 'hidden'}
    <button data-testid="fake-sequence-slot-item" onclick={() => onSelectTick(ticks.length)}>
        {sequenceId}
        {currentTick}
        {isEditing}
    </button>
{/if}
