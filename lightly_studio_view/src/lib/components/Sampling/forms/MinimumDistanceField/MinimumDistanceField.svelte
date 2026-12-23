<script lang="ts">
    import { Input } from '#lib/components/ui/input/index.ts';
    import { Label } from '#lib/components/ui/label/index.ts';
    import FieldTooltip from '#lib/components/FieldTooltip/FieldTooltip.svelte';

    interface Props {
        distance: number;
        disabled?: boolean;
        onchange: (distance: number) => void;
    }
    let { distance, disabled = false, onchange }: Props = $props();
    const id = $props.id();
    // Preserve unfinished numbers such as "1e" while the user types.
    const inputValue = $derived(Number.isNaN(distance) ? null : distance);
</script>

<div class="grid gap-2">
    <div class="flex items-center gap-1.5">
        <Label for={id}>Minimum Distance</Label>
        <FieldTooltip
            content="Selection stops once no remaining sample is at least this far from the already selected samples in embedding space. Larger values keep fewer, more distinct samples."
        />
    </div>
    <Input
        {id}
        {disabled}
        type="number"
        step="any"
        min={0}
        value={inputValue}
        oninput={(event) => onchange(event.currentTarget.valueAsNumber)}
        data-testid="strategy-deduplication-min-distance-input"
        class="[appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none"
    />
</div>
