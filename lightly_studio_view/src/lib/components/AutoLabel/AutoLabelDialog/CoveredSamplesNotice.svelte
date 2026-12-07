<script lang="ts">
    import { Switch } from '$lib/components/ui/switch';

    interface Props {
        coveredSamples: number;
        sampleNoun: string;
        annotationSource: string;
        relabel: boolean;
    }

    let { coveredSamples, sampleNoun, annotationSource, relabel = $bindable() }: Props = $props();
</script>

<div class="space-y-2 rounded-md border p-3 text-sm" data-testid="auto-label-covered">
    <p class="text-muted-foreground">
        {coveredSamples}
        {sampleNoun} are already labeled in this annotation source.
        {relabel ? 'They are labeled again.' : 'They are skipped.'}
    </p>
    <label class="flex items-center justify-between gap-2">
        Label them again (replaces their annotations in '{annotationSource}')
        <Switch bind:checked={relabel} data-testid="auto-label-relabel" />
    </label>
</div>
