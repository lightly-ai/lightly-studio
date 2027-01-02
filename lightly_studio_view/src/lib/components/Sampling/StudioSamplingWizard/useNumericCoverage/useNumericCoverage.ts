import { createQueries } from '@tanstack/svelte-query';
import type { SamplingView } from '../samplingScope';
import { countOptions } from '../samplingViewCounts';

export function useNumericCoverage(getView: () => SamplingView, getFields: () => string[]) {
    const counts = createQueries(() => ({
        queries: getFields().map((field) => countOptions(getView(), { missingField: field }))
    }));
    const checking = () => counts.some((count) => count.fetchStatus !== 'idle');
    return {
        get valid() {
            return (
                counts.length === getFields().length &&
                counts.every((count) => count.isSuccess && count.data === 0)
            );
        },
        get checking() {
            return checking();
        },
        get reason() {
            if (checking()) return 'Checking numeric field coverage…';
            if (counts.some((count) => count.isError))
                return 'Could not check numeric field coverage.';
            const index = counts.findIndex((count) => count.data);
            if (index !== -1)
                return `Some ${getView().mode === 'video' ? 'videos' : 'images'} in this view have no value for ${getFields()[index]}. Choose another field or narrow the view.`;
        },
        get retry() {
            const failed = counts.filter((count) => count.isError);
            return failed.length && !checking()
                ? () => Promise.all(failed.map((count) => count.refetch()))
                : undefined;
        }
    };
}
