<script lang="ts">
    import { Input } from '#lib/components/ui/input/index.ts';
    // Storybook loads this component before the API client and version.json are generated.
    import { formatFloat } from '#lib/utils/formatter/index.ts';

    interface Props {
        id: string;
        label: string;
        endpoint: string;
        integer: boolean;
        unit?: string;
        draft: string;
        dirty: boolean;
        invalid: boolean;
        onCommit: () => void;
        onCancel: () => void;
    }

    let {
        id,
        label,
        endpoint,
        integer,
        unit,
        draft = $bindable(),
        dirty = $bindable(),
        invalid,
        onCommit,
        onCancel
    }: Props = $props();
    let focused = $state(false);
    const showDraft = $derived(focused || dirty || integer || draft === '');

    const handleKeyDown = (event: KeyboardEvent) => {
        if (event.isComposing) return;
        if (event.key !== 'Enter' && event.key !== 'Escape') return;
        event.preventDefault();
        event.stopPropagation();
        if (event.key === 'Escape') onCancel();
        else onCommit();
    };
</script>

<div class="min-w-0 flex-1">
    <label for={id} class="text-xs text-diffuse-foreground">{endpoint}</label>
    <div class="flex items-center gap-1">
        <Input
            {id}
            type="text"
            inputmode={integer ? 'numeric' : 'decimal'}
            aria-label="{label} {endpoint === 'Min' ? 'minimum' : 'maximum'}"
            aria-invalid={invalid}
            aria-describedby={invalid ? `${id}-error` : undefined}
            class="h-8 px-2"
            wrapperClass="min-w-0 flex-1"
            value={showDraft ? draft : formatFloat(Number(draft))}
            oninput={(event) => {
                draft = event.currentTarget.value;
                dirty = true;
            }}
            onfocus={() => (focused = true)}
            onblur={() => {
                focused = false;
                onCommit();
            }}
            onkeydown={handleKeyDown}
        />
        {#if unit}<span class="text-xs text-diffuse-foreground">{unit}</span>{/if}
    </div>
</div>
