<script lang="ts">
    import ChevronDown from '@lucide/svelte/icons/chevron-down';
    import ChevronRight from '@lucide/svelte/icons/chevron-right';
    import Copy from '@lucide/svelte/icons/copy';
    import Trash2 from '@lucide/svelte/icons/trash-2';
    import { Button } from '#lib/components/index.ts';
    import {
        Collapsible,
        CollapsibleContent,
        CollapsibleTrigger
    } from '#lib/components/ui/collapsible/index.ts';

    import {
        STRATEGY_LABELS,
        type DeduplicationParams,
        type MetadataWeightingParams,
        type SimilarityParams,
        type StrategyInstance,
        type StrategyParams,
        type StrategySummaryTag,
        type ClassBalancingParams
    } from '#lib/hooks/useStrategyBuilder/index.ts';
    import DeduplicationForm from '../forms/DeduplicationForm/DeduplicationForm.svelte';
    import MetadataBalancingForm from '../forms/MetadataBalancingForm/MetadataBalancingForm.svelte';
    import MetadataWeightingForm from '../forms/MetadataWeightingForm/MetadataWeightingForm.svelte';
    import SimilarityForm from '../forms/SimilarityForm/SimilarityForm.svelte';
    import ClassBalancingForm from '../forms/ClassBalancingForm/ClassBalancingForm.svelte';
    import SubpartDiversityForm from '../forms/SubpartDiversityForm/SubpartDiversityForm.svelte';
    import StrengthField from '../forms/StrengthField/StrengthField.svelte';
    import Typography from '#lib/components/Typography/Typography.svelte';

    type MetadataBalancingParams = Extract<
        StrategyInstance,
        { type: 'metadata_balancing' }
    >['params'];

    interface Props {
        instance: StrategyInstance;
        tags: StrategySummaryTag[];
        annotationLabels: string[];
        annotationSourceOptions?: { id: string; name: string }[];
        croppableAnnotationSourceOptions?: { id: string; name: string }[];
        metadataFieldNames?: string[];
        categoricalMetadataFieldNames?: string[];
        metadataValuesByKey?: Record<string, string[]>;
        isDuplicateDisabled?: boolean;
        onRemove: () => void;
        onDuplicate: () => void;
        onUpdate: (params: Partial<StrategyParams>) => void;
        onToggleExpand: () => void;
    }
    let {
        instance,
        tags,
        annotationLabels,
        annotationSourceOptions = [],
        croppableAnnotationSourceOptions = [],
        metadataFieldNames = [],
        categoricalMetadataFieldNames = [],
        metadataValuesByKey = {},
        isDuplicateDisabled = false,
        onRemove,
        onDuplicate,
        onUpdate,
        onToggleExpand
    }: Props = $props();
</script>

<div
    class="rounded-md border border-border bg-background p-3"
    data-testid={`strategy-card-${instance.id}`}
>
    <Collapsible open={instance.isExpanded} onOpenChange={() => onToggleExpand()}>
        <div class="flex items-center justify-between gap-3">
            <CollapsibleTrigger
                class="flex min-w-0 flex-1 items-center gap-2 text-left"
                data-testid={`strategy-card-toggle-${instance.id}`}
            >
                {#if instance.isExpanded}
                    <ChevronDown class="size-4 shrink-0" />
                {:else}
                    <ChevronRight class="size-4 shrink-0" />
                {/if}

                <div class="min-w-0">
                    <Typography
                        variant="subtitle2"
                        component="span"
                        className="block truncate text-foreground"
                    >
                        {STRATEGY_LABELS[instance.type]}
                    </Typography>
                </div>
            </CollapsibleTrigger>

            <div class="flex shrink-0 gap-1">
                <Button
                    variant="ghost"
                    icon={Copy}
                    ariaLabel="Duplicate strategy"
                    buttonProps={{
                        type: 'button',
                        size: 'icon',
                        onclick: onDuplicate,
                        disabled: isDuplicateDisabled,
                        'data-testid': `strategy-card-duplicate-${instance.id}`
                    }}
                />
                <Button
                    variant="ghost"
                    icon={Trash2}
                    ariaLabel="Remove strategy"
                    buttonProps={{
                        type: 'button',
                        size: 'icon',
                        onclick: onRemove,
                        'data-testid': `strategy-card-remove-${instance.id}`
                    }}
                />
            </div>
        </div>

        <CollapsibleContent forceMount>
            {#if instance.isExpanded}
                <div class="mt-3 border-t border-border pt-3">
                    {#if instance.type === 'diversity'}
                        <StrengthField
                            strength={instance.params.strength}
                            id={`diversity-strength-${instance.id}`}
                            testid={`strategy-diversity-strength-input-${instance.id}`}
                            min={0}
                            onUpdate={(strength) => onUpdate({ strength })}
                        />
                    {:else if instance.type === 'deduplication'}
                        <DeduplicationForm
                            params={instance.params as DeduplicationParams}
                            {onUpdate}
                        />
                    {:else if instance.type === 'typicality'}
                        <StrengthField
                            strength={instance.params.strength}
                            id={`typicality-strength-${instance.id}`}
                            testid={`strategy-typicality-strength-input-${instance.id}`}
                            onUpdate={(strength) => onUpdate({ strength })}
                        />
                    {:else if instance.type === 'similarity'}
                        <SimilarityForm
                            params={instance.params as SimilarityParams}
                            {tags}
                            {onUpdate}
                        />
                    {:else if instance.type === 'metadata_weighting'}
                        <MetadataWeightingForm
                            params={instance.params as MetadataWeightingParams}
                            {metadataFieldNames}
                            {onUpdate}
                        />
                    {:else if instance.type === 'metadata_balancing'}
                        <MetadataBalancingForm
                            instanceId={instance.id}
                            params={instance.params as MetadataBalancingParams}
                            metadataFieldNames={categoricalMetadataFieldNames}
                            {metadataValuesByKey}
                            {onUpdate}
                        />
                    {:else if instance.type === 'class_balancing'}
                        <ClassBalancingForm
                            instanceId={instance.id}
                            params={instance.params as ClassBalancingParams}
                            {annotationLabels}
                            {annotationSourceOptions}
                            {onUpdate}
                        />
                    {:else if instance.type === 'subpart_diversity'}
                        <SubpartDiversityForm
                            instanceId={instance.id}
                            params={instance.params}
                            annotationSourceOptions={croppableAnnotationSourceOptions}
                            {onUpdate}
                        />
                    {/if}
                </div>
            {/if}
        </CollapsibleContent>
    </Collapsible>
</div>
