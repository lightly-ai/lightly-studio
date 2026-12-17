<script lang="ts">
    import type { DeduplicationParams, StrategyParams } from '$lib/hooks/useStrategyBuilder';
    import { MinimumDistanceField } from '$lib/components/Sampling/forms/MinimumDistanceField';
    import { StrengthField } from '$lib/components/Sampling/forms/StrengthField';

    interface Props {
        params: DeduplicationParams;
        onUpdate: (params: Partial<StrategyParams>) => void;
    }
    let { params, onUpdate }: Props = $props();
</script>

<div class="grid gap-3" data-testid="deduplication-form">
    <MinimumDistanceField
        distance={params.stopping_condition_minimum_distance}
        onchange={(distance) => onUpdate({ stopping_condition_minimum_distance: distance })}
    />
    <StrengthField
        strength={params.strength}
        id="deduplication-strength"
        testid="strategy-deduplication-strength-input"
        min={0}
        onUpdate={(strength) => onUpdate({ strength })}
    />
</div>
