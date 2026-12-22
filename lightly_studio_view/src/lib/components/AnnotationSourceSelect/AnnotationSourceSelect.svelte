<script lang="ts">
    import { Select } from '#lib/components/Select/index.ts';

    interface SourceOption {
        id: string;
        name: string;
    }

    interface Props {
        /** Annotation sources (collections) to choose from. */
        sourceOptions: SourceOption[];
        /** Currently selected source id. */
        selectedSource?: string;
        /** Placeholder text shown in the trigger when nothing is selected. */
        placeholder?: string;
        /** Allow clearing the current selection by clicking the selected item again. */
        allowDeselect?: boolean;
        /** Optional notification when the selection changes (the value also flows out via `bind:selectedSource`). */
        onSelect?: (sourceId: string) => void;
        /** `id` forwarded to the trigger element so a `<label for>` can reference it. */
        id?: string;
    }

    let {
        sourceOptions,
        selectedSource = $bindable(),
        placeholder = 'Select a source...',
        allowDeselect = false,
        onSelect,
        id
    }: Props = $props();

    const items = $derived(
        sourceOptions.map((option) => ({
            value: option.id,
            label: option.name,
            testId: `annotation-source-option-${option.name}`
        }))
    );
</script>

<Select
    {items}
    value={selectedSource}
    {placeholder}
    {allowDeselect}
    class="w-full"
    testId="annotation-source-trigger"
    selectProps={id ? { id } : undefined}
    onValueChange={(value) => {
        selectedSource = value;
        onSelect?.(value);
    }}
/>
