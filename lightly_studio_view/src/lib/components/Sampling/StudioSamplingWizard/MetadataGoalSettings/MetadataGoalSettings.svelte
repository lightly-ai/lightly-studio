<script lang="ts">
    import { Button } from '#lib/components/ui/button/index.ts';
    import { Select, type SelectItem } from '#lib/components/Select/index.ts';
    import type { MetadataGoal, MetadataSettings } from './metadataGoals';

    interface Props {
        goal: MetadataGoal;
        items: SelectItem[];
        settings: MetadataSettings;
        reason?: string;
        onretry?: () => void;
        disabled: boolean;
        onchange: (patch: Partial<MetadataSettings>) => void;
    }
    let { goal, items, settings, reason, onretry, disabled, onchange }: Props = $props();
    const id = $props.id();
    const label = $derived(goal === 'balance' ? 'Balance by' : 'Numeric field');
    const selected = $derived(items.some(({ value }) => value === settings[goal]));
    const directions = [
        { value: '1', label: 'Higher values' },
        { value: '-1', label: 'Lower values' }
    ];
</script>

<div class="space-y-1 text-sm">
    <label for={id} class="font-medium">{label}</label>
    <Select
        {items}
        value={settings[goal]}
        disabled={disabled || !items.length}
        class="w-full"
        selectProps={{ id }}
        triggerLabel={selected ? undefined : 'Selection unavailable'}
        onValueChange={(value) => onchange({ [goal]: value })}
    />
    {#if reason}<p role="status" class="text-xs text-muted-foreground">{reason}</p>{/if}
    {#if onretry}<Button variant="outline" onclick={onretry} {disabled}>Retry</Button>{/if}
</div>
{#if goal === 'numeric'}
    <div class="space-y-1 text-sm">
        <label for={id + '-prefer'} class="font-medium">Prefer</label>
        <Select
            items={directions}
            value={String(settings.numericStrength)}
            {disabled}
            class="w-full"
            selectProps={{ id: id + '-prefer' }}
            onValueChange={(value) => onchange({ numericStrength: Number(value) })}
        />
    </div>
{/if}
