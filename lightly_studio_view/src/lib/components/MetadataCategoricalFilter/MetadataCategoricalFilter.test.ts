import { fireEvent, render, screen, within } from '@testing-library/svelte';
import { describe, expect, it, vi } from 'vitest';
import MetadataCategoricalFilter from './MetadataCategoricalFilter.svelte';
import type { CategoricalMetadataBucket } from '#lib/hooks/useCategoricalMetadataDistribution/types.ts';

const buckets: CategoricalMetadataBucket[] = [
    {
        id: 'literal-missing',
        kind: 'value',
        value: 'Missing',
        label: 'Missing',
        count: 4
    },
    { id: 'missing', kind: 'missing', value: null, label: 'Missing', count: 3 },
    { id: 'other', kind: 'other', label: 'Other', count: 2 }
];

const defaultProps = {
    buckets,
    selectedValues: [] as (string | null)[],
    onToggle: vi.fn(),
    onSetValues: vi.fn(),
    onClear: vi.fn()
};

describe('MetadataCategoricalFilter', () => {
    it('shows the values of a list field inline, under its heading', async () => {
        const onToggle = vi.fn();
        render(MetadataCategoricalFilter, {
            props: {
                ...defaultProps,
                layout: 'list',
                fieldLabel: 'location',
                buckets: [
                    { id: 'city', kind: 'value', value: 'city', label: 'city', count: 3 },
                    { id: 'rural', kind: 'value', value: 'rural', label: 'rural', count: 2 }
                ],
                onToggle
            }
        });

        const field = screen.getByTestId('metadata-categorical-filter');
        expect(within(field).getByRole('heading', { name: 'location' })).toBeVisible();
        expect(within(field).queryByTestId('metadata-categorical-filter-trigger')).toBeNull();

        await fireEvent.click(
            within(field).getByRole('checkbox', { name: 'Select value city, 3 samples' })
        );
        expect(onToggle).toHaveBeenCalledWith('city');
    });

    it('collapses a list field and hides its values', async () => {
        const onToggleExpanded = vi.fn();
        const listProps = {
            ...defaultProps,
            layout: 'list' as const,
            fieldLabel: 'location',
            selectedValues: ['city', 'rural'],
            buckets: [
                { id: 'city', kind: 'value' as const, value: 'city', label: 'city', count: 3 },
                { id: 'rural', kind: 'value' as const, value: 'rural', label: 'rural', count: 2 }
            ],
            onToggleExpanded
        };
        const { rerender } = render(MetadataCategoricalFilter, {
            props: { ...listProps, expanded: true }
        });

        const field = screen.getByTestId('metadata-categorical-filter');
        expect(within(field).getAllByRole('checkbox')).toHaveLength(2);

        await fireEvent.click(within(field).getByRole('button', { name: 'location' }));
        expect(onToggleExpanded).toHaveBeenCalledOnce();

        await rerender({ ...listProps, expanded: false });
        expect(within(field).queryByRole('checkbox')).toBeNull();
    });

    describe('list header', () => {
        const city = { id: 'city', kind: 'value' as const, value: 'city', label: 'city', count: 3 };
        const rural = {
            id: 'rural',
            kind: 'value' as const,
            value: 'rural',
            label: 'rural',
            count: 2
        };
        const town = { id: 'town', kind: 'value' as const, value: 'town', label: 'town', count: 1 };
        const listProps = {
            ...defaultProps,
            layout: 'list' as const,
            fieldLabel: 'location',
            checked: true,
            selectedValues: ['city', 'rural']
        };

        it('shows "2 of 3" when values are loaded', () => {
            render(MetadataCategoricalFilter, {
                props: { ...listProps, buckets: [city, rural, town], expanded: false }
            });
            expect(screen.getByText('2 of 3')).toBeVisible();
        });

        it('counts only selectable values in "N of M"', () => {
            const other = { id: 'other', kind: 'other' as const, label: 'Other', count: 5 };
            render(MetadataCategoricalFilter, {
                props: { ...listProps, buckets: [city, rural, other], expanded: false }
            });
            expect(screen.getByText('2 of 2')).toBeVisible();
        });

        it('shows no summary while not all values are loaded', () => {
            render(MetadataCategoricalFilter, {
                props: {
                    ...listProps,
                    buckets: [city, rural],
                    expanded: false,
                    allValuesLoaded: false
                }
            });
            expect(screen.queryByText(/ of /)).not.toBeInTheDocument();
        });

        it('shows no summary until the values are loaded', () => {
            render(MetadataCategoricalFilter, {
                props: { ...listProps, buckets: [], expanded: false }
            });
            expect(screen.queryByText(/ of |selected/)).not.toBeInTheDocument();
        });

        it('calls onClearField when the checkbox is unchecked', async () => {
            const onClearField = vi.fn();
            render(MetadataCategoricalFilter, {
                props: { ...listProps, buckets: [city, rural, town], onClearField }
            });
            await fireEvent.click(screen.getByRole('checkbox', { name: 'location filter' }));
            expect(onClearField).toHaveBeenCalledOnce();
        });

        it('shows no checkbox in the header when checked is not set', () => {
            render(MetadataCategoricalFilter, {
                props: { ...listProps, checked: undefined, buckets: [], selectedValues: [] }
            });
            expect(screen.queryByRole('checkbox', { name: 'location filter' })).toBeNull();
        });
    });

    it('shows the initial load error and retry action when no values have loaded', async () => {
        const onRetry = vi.fn();
        render(MetadataCategoricalFilter, {
            props: {
                ...defaultProps,
                layout: 'list',
                buckets: [],
                error: 'Request failed',
                onRetry
            }
        });

        expect(screen.getByText('Could not load metadata distribution.')).toBeVisible();
        expect(screen.getByRole('alert')).toBeVisible();
        await fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
        expect(onRetry).toHaveBeenCalledOnce();
    });

    it('keeps the summary and the chevron as direct children of the trigger', () => {
        render(MetadataCategoricalFilter, { props: defaultProps });

        // `justify-between` only right-aligns the chevron while both are flex
        // children of the button, and `truncate` needs the summary to stay one.
        const trigger = screen.getByTestId('metadata-categorical-filter-trigger');
        const summary = trigger.querySelector(':scope > span');

        expect(summary).toHaveClass('truncate');
        expect(trigger.querySelector(':scope > svg')).toBeInTheDocument();
    });

    it('keeps retained selections usable during updates and offers retry after errors', async () => {
        const onToggle = vi.fn();
        const onRetry = vi.fn();
        render(MetadataCategoricalFilter, {
            props: {
                ...defaultProps,
                fieldLabel: 'City',
                buckets: [{ id: 'basel', kind: 'value', value: 'Basel', label: 'Basel', count: 1 }],
                selectedValues: ['Zurich'],
                updating: true,
                error: 'Request failed',
                onRetry,
                onToggle
            }
        });

        expect(screen.getByText('Updating…')).toBeVisible();
        expect(screen.getByRole('alert')).toHaveTextContent(
            'Could not update metadata distribution.'
        );
        await fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
        expect(onRetry).toHaveBeenCalledOnce();
        await fireEvent.click(screen.getByTestId('metadata-categorical-filter-trigger'));
        const retained = screen.getByRole('checkbox', {
            name: 'Select value Zurich, count unavailable'
        });
        await fireEvent.click(retained);
        expect(onToggle).toHaveBeenCalledWith('Zurich');
        expect(screen.getByText('Not in current results')).toBeVisible();
    });

    it('keeps literal Missing and semantic Missing distinct and disables Other', async () => {
        const onToggle = vi.fn();
        render(MetadataCategoricalFilter, {
            props: { ...defaultProps, selectedValues: ['Missing'], onToggle }
        });

        await fireEvent.click(screen.getByTestId('metadata-categorical-filter-trigger'));
        const literal = screen.getByRole('checkbox', {
            name: 'Select value Missing (value), 4 samples'
        });
        const missing = screen.getByRole('checkbox', {
            name: 'Select missing metadata, 3 samples'
        });
        expect(literal).toBeChecked();
        expect(missing).not.toBeChecked();
        expect(screen.getByText('Other is an aggregate and cannot be selected.')).toBeVisible();
        expect(screen.queryByRole('checkbox', { name: /Other/ })).not.toBeInTheDocument();

        await fireEvent.click(missing);
        expect(onToggle).toHaveBeenCalledWith(null);
    });

    it('searches values and clears the controlled selection', async () => {
        const searchableBuckets: CategoricalMetadataBucket[] = [
            ...buckets,
            ...Array.from({ length: 5 }, (_, index) => ({
                id: `value-${index}`,
                kind: 'value' as const,
                value: `value-${index}`,
                label: `value-${index}`,
                count: index + 1
            }))
        ];
        const onClear = vi.fn();
        render(MetadataCategoricalFilter, {
            props: { ...defaultProps, buckets: searchableBuckets, selectedValues: [null], onClear }
        });
        await fireEvent.click(screen.getByTestId('metadata-categorical-filter-trigger'));
        await fireEvent.input(screen.getByLabelText('Search values'), {
            target: { value: 'not present' }
        });
        expect(screen.getByText('No values found.')).toBeVisible();
        await fireEvent.click(screen.getByRole('button', { name: 'Clear' }));
        expect(onClear).toHaveBeenCalledOnce();
    });

    it('keeps a selected value removable when it is absent from the latest response', async () => {
        const onToggle = vi.fn();
        render(MetadataCategoricalFilter, {
            props: { ...defaultProps, buckets: [], selectedValues: ['stale'], onToggle }
        });

        await fireEvent.click(screen.getByTestId('metadata-categorical-filter-trigger'));
        expect(screen.queryByLabelText('Search values')).not.toBeInTheDocument();
        expect(screen.getByText('Not in current results')).toBeVisible();
        await fireEvent.click(
            screen.getByRole('checkbox', {
                name: 'Select value stale, count unavailable'
            })
        );
        expect(onToggle).toHaveBeenCalledWith('stale');
    });

    it('disambiguates a retained literal Other from the aggregate bucket', async () => {
        const onToggle = vi.fn();
        render(MetadataCategoricalFilter, {
            props: { ...defaultProps, selectedValues: ['Other'], onToggle }
        });

        expect(screen.getByTestId('metadata-categorical-filter-trigger')).toHaveTextContent(
            'Other (value)'
        );
        await fireEvent.click(screen.getByTestId('metadata-categorical-filter-trigger'));
        expect(screen.getAllByText('Other (value)')).toHaveLength(2);
        expect(screen.getByText('Other is an aggregate and cannot be selected.')).toBeVisible();
        await fireEvent.click(
            screen.getByRole('checkbox', {
                name: 'Select value Other (value), count unavailable'
            })
        );
        expect(onToggle).toHaveBeenCalledWith('Other');
    });

    it('shows search only above five returned concrete values', async () => {
        const fiveConcrete: CategoricalMetadataBucket[] = [
            ...Array.from({ length: 5 }, (_, index) => ({
                id: `value-${index}`,
                kind: 'value' as const,
                value: `value-${index}`,
                label: `value-${index}`,
                count: index + 1
            })),
            { id: 'missing', kind: 'missing', value: null, label: 'Missing', count: 3 },
            { id: 'other', kind: 'other', label: 'Other', count: 2 }
        ];
        render(MetadataCategoricalFilter, {
            props: { ...defaultProps, buckets: fiveConcrete, selectedValues: ['retained'] }
        });

        await fireEvent.click(screen.getByTestId('metadata-categorical-filter-trigger'));
        expect(screen.queryByLabelText('Search values')).not.toBeInTheDocument();
        expect(screen.getByText('Not in current results')).toBeVisible();
    });

    it('shows "Select all" and "Clear" for list values and renders 50 rows at a time', async () => {
        const manyBuckets: CategoricalMetadataBucket[] = Array.from({ length: 60 }, (_, index) => ({
            id: `value-${index}`,
            kind: 'value' as const,
            value: `value-${index}`,
            label: `value-${index}`,
            count: 1
        }));
        const onSetValues = vi.fn();
        const onClear = vi.fn();
        render(MetadataCategoricalFilter, {
            props: {
                ...defaultProps,
                layout: 'list',
                buckets: manyBuckets,
                selectedValues: ['value-0'],
                onSetValues,
                onClear
            }
        });

        expect(screen.getAllByTestId('metadata-value-list-item')).toHaveLength(50);
        await fireEvent.click(screen.getByRole('button', { name: 'Show 10 more' }));
        expect(screen.getAllByTestId('metadata-value-list-item')).toHaveLength(60);

        await fireEvent.click(screen.getByRole('button', { name: 'Select all' }));
        expect(onSetValues).toHaveBeenCalledOnce();
        expect(onSetValues).toHaveBeenCalledWith(manyBuckets.map((bucket) => bucket.label));

        await fireEvent.click(screen.getByRole('button', { name: 'Clear' }));
        expect(onClear).toHaveBeenCalledOnce();
    });
});
