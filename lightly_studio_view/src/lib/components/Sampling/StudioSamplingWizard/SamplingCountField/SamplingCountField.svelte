<script lang="ts">
    import { Input } from '$lib/components/ui/input';
    interface Props {
        count: number | null | undefined;
        available: number | undefined;
        isError: boolean;
        disabled: boolean;
        onchange: (value: number | undefined) => void;
    }
    let { count, available, isError, disabled, onchange }: Props = $props();
    const statusId = $props.id();
</script>

<label class="space-y-1 text-sm font-medium">
    Number of images
    <Input
        type="number"
        aria-describedby={statusId}
        min="1"
        max={available}
        {disabled}
        value={count ?? ''}
        oninput={({ currentTarget: input }) =>
            onchange(input.value ? input.valueAsNumber : undefined)}
    />
</label>
<p id={statusId} class="text-sm text-muted-foreground">
    {#if available === undefined}
        {isError ? 'Could not load the current view.' : 'Waiting for the current view…'}
    {:else}
        {available} {available === 1 ? 'image' : 'images'} in the current view.
    {/if}
</p>
