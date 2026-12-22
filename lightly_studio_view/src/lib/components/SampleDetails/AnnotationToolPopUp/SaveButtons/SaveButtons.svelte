<script lang="ts">
    import { Button } from '#lib/components/ui/button/index.ts';
    import { cn } from '#lib/utils/index.ts';

    interface Props {
        saveLabel?: string;
        subtleReset?: boolean;
        canSave: boolean;
        isSaving?: boolean;
        onSave: () => void;
        onClear: () => void;
    }

    let {
        saveLabel = 'Done',
        subtleReset = false,
        canSave,
        isSaving = false,
        onSave,
        onClear
    }: Props = $props();
</script>

<div class="flex gap-1.5">
    <Button class="h-8 flex-1" disabled={!canSave || isSaving} onclick={onSave}>
        {isSaving ? 'Saving…' : saveLabel}
    </Button>
    <Button
        variant={subtleReset ? 'ghost' : 'outline'}
        class={cn('h-8', !subtleReset && 'flex-1')}
        disabled={isSaving}
        onclick={onClear}
    >
        Reset
    </Button>
</div>
