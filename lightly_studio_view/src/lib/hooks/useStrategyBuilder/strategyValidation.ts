import {
    type ClassBalancingTargetDistributionMode,
    type ClassBalancingTargetRow,
    type StrategyInstance
} from './types';

function validStrength({ type, params }: StrategyInstance): boolean {
    const signed = type === 'typicality' || type === 'similarity' || type === 'metadata_weighting';
    return Number.isFinite(params.strength) && (signed || params.strength >= 0);
}

function isTargetDistributionValid(params: {
    target_distribution_mode: ClassBalancingTargetDistributionMode;
    target_distribution: ClassBalancingTargetRow[];
}): boolean {
    if (params.target_distribution_mode !== 'dictionary') {
        return true;
    }
    if (
        params.target_distribution.length === 0 ||
        !params.target_distribution.every(
            (row) =>
                row.class_name.trim().length > 0 && Number.isFinite(row.weight) && row.weight >= 0
        )
    ) {
        return false;
    }
    // Duplicate rows collapse into a single target on submit, dropping part of
    // the distribution the user entered. Compared raw, like the API mapping keys them.
    const names = params.target_distribution.map((row) => row.class_name);
    return new Set(names).size === names.length;
}

export function isStrategyInstanceValid(instance: StrategyInstance): boolean {
    if (!validStrength(instance)) {
        return false;
    }

    if (instance.type === 'deduplication') {
        const distance = instance.params.stopping_condition_minimum_distance;
        return Number.isFinite(distance) && distance >= 0;
    }

    if (instance.type === 'similarity') {
        return instance.params.query_tag_id.trim().length > 0;
    }

    if (instance.type === 'metadata_weighting') {
        return instance.params.metadata_key.trim().length > 0;
    }

    if (instance.type === 'class_balancing') {
        return isTargetDistributionValid(instance.params);
    }

    if (instance.type === 'metadata_balancing') {
        return (
            instance.params.metadata_key.trim().length > 0 &&
            isTargetDistributionValid(instance.params)
        );
    }

    return true;
}
