<script lang="ts">
    import {
        AttributeValueSource,
        type AttributeValueView
    } from '#lib/api/lightly_studio_local/index.ts';

    interface Props {
        /** Values of one annotation, in display order. */
        values?: readonly AttributeValueView[] | null;
    }

    const { values }: Props = $props();

    const INHERITED_HINT = 'from an earlier frame';

    const isInherited = (source: AttributeValueSource) => source === AttributeValueSource.INHERITED;

    const getFullLine = (value: AttributeValueView) => {
        const line = `${value.attribute.name}: ${value.option.name}`;
        return isInherited(value.source) ? `${line} ${INHERITED_HINT}` : line;
    };
</script>

{#if values?.length}
    <!-- The text size and color come from the parent, so that they match its other fields.
         The size containment keeps a long line from widening the panel around it. -->
    <div class="flex w-full flex-col gap-1.5 contain-inline-size">
        <div>Attributes:</div>
        {#each values as value (value.attribute.attribute_id)}
            <div
                class="flex min-w-0 items-baseline gap-1"
                title={getFullLine(value)}
                data-testid="attribute-value"
            >
                <!-- The hint shrinks first, so that the name and the value stay readable. It never
                     disappears, because an inherited value must not look like a set one. -->
                <span class="min-w-0 truncate">{value.attribute.name}:</span>
                <span class="max-w-[60%] shrink-0 truncate text-foreground">
                    {value.option.name}
                </span>
                {#if isInherited(value.source)}
                    <span class="min-w-10 shrink-[1000] truncate text-muted-foreground">
                        {INHERITED_HINT}
                    </span>
                {/if}
            </div>
        {/each}
    </div>
{/if}
