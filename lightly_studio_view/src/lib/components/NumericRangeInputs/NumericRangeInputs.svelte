<script lang="ts">
    import { untrack } from 'svelte';
    import NumericRangeEndpoint from './NumericRangeEndpoint.svelte';

    interface Props {
        label: string;
        bound: { min: number; max: number };
        value: { min: number; max: number };
        integer?: boolean;
        unit?: string;
        onValueCommit: (values: number[]) => void;
    }

    const { label, bound, value, integer = false, unit, onValueCommit }: Props = $props();
    const id = $props.id();
    let drafts = $state(['', '']);
    let dirty = $state([false, false]);
    let errors = $state(['', '']);
    let pending: number[] | undefined;

    const reset = (preserve = false) => {
        drafts = [value.min, value.max].map((n, i) =>
            preserve && dirty[i] ? drafts[i] : String(n)
        );
        if (!preserve) {
            dirty = [false, false];
            errors = ['', ''];
        }
    };
    $effect(() => {
        const acknowledged = [value.min, value.max].every((n, i) => n === pending?.[i]);
        pending = undefined;
        untrack(() => reset(acknowledged));
    });

    const applyDraft = (index: number, range: number[]) => {
        const number = drafts[index].trim() ? Number(drafts[index]) : NaN;
        const min = index === 0 ? bound.min : range[0];
        const max = index === 0 ? range[1] : bound.max;
        if (!Number.isFinite(number) || (integer && !Number.isInteger(number))) {
            errors[index] =
                `Enter a ${integer ? 'whole number' : 'value'} between ${min} and ${max}.`;
            return;
        }
        const clamped = Math.min(bound.max, Math.max(bound.min, number));
        if (clamped < min || clamped > max) {
            errors[index] = `Enter a value between ${min} and ${max}.`;
            return;
        }
        errors[index] = '';
        dirty[index] = false;
        drafts[index] = String(clamped);
        range[index] = clamped;
    };

    const commit = (index: number) => {
        if (!dirty[index]) return;
        const current = pending ?? [value.min, value.max];
        const range = [...current];
        applyDraft(index, range);
        if (range[index] === current[index]) return;
        const other = 1 - index;
        if (errors[other]) applyDraft(other, range);
        pending = range;
        onValueCommit(range);
    };
</script>

<div class="grid grid-cols-2 gap-x-2 gap-y-1">
    {#each ['Min', 'Max'] as endpoint, index}
        <NumericRangeEndpoint
            id="{id}-{index}"
            {label}
            {endpoint}
            {integer}
            {unit}
            bind:draft={drafts[index]}
            bind:dirty={dirty[index]}
            invalid={!!errors[index]}
            onCommit={() => commit(index)}
            onCancel={() => reset()}
        />
    {/each}
    {#each errors as error, index}
        {#if error}
            <p
                id="{id}-{index}-error"
                role="alert"
                class="col-span-2 text-sm text-destructive-text"
            >
                {index === 0 ? 'Min' : 'Max'}: {error}
            </p>
        {/if}
    {/each}
</div>
