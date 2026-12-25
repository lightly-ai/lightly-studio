import type { SampleFilter } from '#lib/api/lightly_studio_local/index.ts';

export type NamedFilters = NonNullable<SampleFilter['named_filters']>;

/**
 * Copies `namedFilters` with the values of one name replaced. An empty list removes the name.
 * Returns `undefined` when no names are left. Never mutates `namedFilters`.
 */
export function withNamedFilter(
    namedFilters: SampleFilter['named_filters'],
    name: string,
    values: string[]
): NamedFilters | undefined {
    const result: NamedFilters = { ...namedFilters, [name]: values };
    if (values.length === 0) delete result[name];
    return Object.keys(result).length > 0 ? result : undefined;
}
