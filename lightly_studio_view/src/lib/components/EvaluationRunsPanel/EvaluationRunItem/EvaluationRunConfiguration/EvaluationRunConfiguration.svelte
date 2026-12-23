<script lang="ts">
    import { Button, Typography } from '#lib/components/index.ts';
    import Pencil from '@lucide/svelte/icons/pencil';

    interface Props {
        configuration: Record<string, unknown> | null;
        onEdit?: () => void;
    }
    let { configuration, onEdit }: Props = $props();
    const entries = $derived(Object.entries(configuration ?? {}));
    const labels: Record<string, string> = {
        iou_threshold: 'Minimum overlap (IoU)',
        classwise: 'Class matching',
        compute_average_precision: 'Average precision'
    };
    type SettingFormatter = (value: unknown) => string | undefined;
    const formatBoolean =
        (trueText: string, falseText: string): SettingFormatter =>
        (value) => {
            if (typeof value !== 'boolean') return undefined;
            return value ? trueText : falseText;
        };
    const settingFormatters = new Map<string, SettingFormatter>([
        ['classwise', formatBoolean('Same class only', 'Any class')],
        ['compute_average_precision', formatBoolean('Computed', 'Not computed')],
        ['iou_threshold', (value) => (typeof value === 'number' ? value.toFixed(2) : undefined)]
    ]);
    const formatRawValue = (value: unknown): string => {
        if (value === null || value === undefined) return '—';
        return typeof value === 'object' ? JSON.stringify(value) : String(value);
    };
    const formatValue = (key: string, value: unknown): string =>
        settingFormatters.get(key)?.(value) ?? formatRawValue(value);
</script>

<section>
    <div class="mb-2 flex items-center justify-between gap-2">
        <Typography variant="subtitle2" component="h3">Matching settings</Typography>
        {#if onEdit && configuration !== null}
            <Button icon={Pencil} buttonProps={{ size: 'xs', onclick: onEdit }}>Edit</Button>
        {/if}
    </div>
    {#if entries.length === 0}
        <Typography variant="body2" className="text-muted-foreground">
            No configuration recorded.
        </Typography>
    {:else}
        <dl
            class="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-2"
            data-testid="evaluation-run-config"
        >
            {#each entries as [key, value] (key)}
                <dt class="text-sm text-muted-foreground">{labels[key] ?? key}</dt>
                <dd class="break-words text-right text-sm">{formatValue(key, value)}</dd>
            {/each}
        </dl>
        {#if typeof configuration?.iou_threshold === 'number'}
            <p class="mt-2 text-xs text-muted-foreground">
                Higher IoU requires a closer overlap to count as a match.
            </p>
        {/if}
    {/if}
</section>
