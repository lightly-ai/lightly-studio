import type { QueryStatus } from '@tanstack/svelte-query';
import { createStrategyInstance } from '#lib/hooks/index.ts';
import { unavailableReasons, type PanelGoal } from '../../samplingGoals';
import type { useStrategyFields } from '../../useSamplingCombinationDialog/useStrategyOptions.svelte';

export type MetadataGoal = 'balance' | 'numeric';
export function isMetadataGoal(goal: PanelGoal): goal is MetadataGoal {
    return goal === 'balance' || goal === 'numeric';
}
export interface MetadataSettings {
    balance?: string;
    numeric?: string;
    numericStrength: number;
}

const fieldPrefix = 'field:';
const classes = { value: 'classes', label: 'Annotation classes' };
type MetadataFieldOptions = Pick<
    ReturnType<typeof useStrategyFields>,
    | 'hasAnnotationLabels'
    | 'categoricalMetadataFieldNames'
    | 'metadataFieldNames'
    | 'metadataStatus'
    | 'labelsStatus'
>;

export function metadataOptions(options: MetadataFieldOptions) {
    const choices = {
        balance: [
            ...(options.hasAnnotationLabels ? [classes] : []),
            ...options.categoricalMetadataFieldNames.map((name) => ({
                value: fieldPrefix + name,
                label: name === classes.label ? name + ' (metadata)' : name
            }))
        ],
        numeric: options.metadataFieldNames.map((name) => ({ value: name, label: name }))
    };
    const { metadataStatus, labelsStatus } = options;
    const unavailable = {
        balance: unavailableReason('balance', choices.balance.length, metadataStatus, labelsStatus),
        numeric: unavailableReason('numeric', choices.numeric.length, metadataStatus)
    };
    return { choices, unavailable };
}
function unavailableReason(goal: MetadataGoal, count: number, ...statuses: QueryStatus[]) {
    if (count) return;
    if (statuses.includes('pending')) return 'Loading sampling options…';
    if (statuses.includes('error')) return 'Could not load sampling options.';
    return unavailableReasons[goal];
}

export function metadataPreset(goal: MetadataGoal, field: string | undefined, strength: number) {
    if (!field) return [];
    if (goal === 'balance' && field === classes.value)
        return [createStrategyInstance('class_balancing')];
    if (goal === 'balance') {
        const strategy = createStrategyInstance('metadata_balancing');
        strategy.params.metadata_key = field.slice(fieldPrefix.length);
        return [strategy];
    }
    const strategy = createStrategyInstance('metadata_weighting');
    strategy.params.metadata_key = field;
    strategy.params.strength = strength;
    return [strategy];
}
