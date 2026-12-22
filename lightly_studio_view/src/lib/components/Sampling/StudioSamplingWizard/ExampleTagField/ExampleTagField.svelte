<script lang="ts">
    import { Select } from '#lib/components/Select/index.ts';
    import { Button } from '#lib/components/ui/button/index.ts';
    import type { ExampleTagState } from './useExampleTag';

    interface Props {
        sampleType?: 'image' | 'video';
        examples: ExampleTagState;
        disabled: boolean;
        onchange: (value: string) => void;
    }
    let { sampleType = 'image', examples, disabled, onchange }: Props = $props();
    const id = $props.id();
    const { status, items, value, retry } = $derived(examples);
</script>

<div class="grid gap-1 text-sm">
    <label for={id} class="font-medium">Example tag</label>
    <Select
        {items}
        {value}
        disabled={disabled || status === 'loading-tags' || status === 'tags-error' || !items.length}
        placeholder="Choose an example tag"
        class="w-full"
        selectProps={{ id }}
        onValueChange={onchange}
    />
    {#if status === 'tags-error' || status === 'images-error'}
        <p role="alert">
            {status === 'tags-error'
                ? 'Could not load the example tags.'
                : `Could not load the example ${sampleType}s.`}
        </p>
        <Button variant="outline" onclick={retry} {disabled}>Retry</Button>
    {:else if status === 'loading-tags' || status === 'loading-images'}
        <p role="status">
            {status === 'loading-tags'
                ? 'Loading example tags…'
                : `Loading example ${sampleType}s…`}
        </p>
    {:else if status === 'empty'}
        <p role="status">Choose an example tag that contains {sampleType}s.</p>
    {:else if status === 'unembedded'}
        <p role="status">Choose an example tag with embeddings for at least one {sampleType}.</p>
    {:else if status === 'no-tags'}
        <p role="status">Create a sample tag containing example {sampleType}s.</p>
    {:else if status === 'missing'}
        <p role="status">This example tag is unavailable. Choose another tag.</p>
    {:else}
        <p class="text-xs text-muted-foreground">
            {sampleType === 'video' ? 'Videos' : 'Images'} with this tag guide the search and can appear
            in the results.
        </p>
    {/if}
</div>
