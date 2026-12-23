import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { get, writable, type Writable } from 'svelte/store';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import LabelsMenu from './LabelsMenu.svelte';
import type { Annotation } from '#lib/types.ts';
import { useUnannotatedSamplesFilter } from '#lib/hooks/index.ts';

vi.mock('#lib/hooks/useSaveAnnotationClassColor/useSaveAnnotationClassColor.svelte.ts', () => ({
    useSaveAnnotationClassColor: () => ({ saveClassColor: vi.fn().mockResolvedValue(undefined) })
}));

const mocks = vi.hoisted(() => ({
    selectedCollectionIds: null as unknown as Writable<string[]>,
    allSourcesHidden: null as unknown as Writable<boolean>,
    enforceColoringByClassStore: null as unknown as Writable<boolean>,
    hiddenClassNamesStore: null as unknown as Writable<string[]>,
    toggleClassVisibility: vi.fn()
}));

vi.mock('#lib/hooks/useAnnotationCollectionsFilter/useAnnotationCollectionsFilter.ts', async () => {
    const { derived, writable } = await import('svelte/store');
    mocks.selectedCollectionIds = writable<string[]>([]);
    mocks.allSourcesHidden = writable<boolean>(false);
    const multipleSourcesVisible = derived(mocks.selectedCollectionIds, ($ids) => $ids.length > 1);
    return {
        useAnnotationCollectionsFilter: () => ({
            selectedCollectionIds: mocks.selectedCollectionIds,
            allSourcesHidden: mocks.allSourcesHidden,
            multipleSourcesVisible
        })
    };
});

vi.mock('#lib/hooks/useSettings.ts', async () => {
    const { writable } = await import('svelte/store');
    mocks.enforceColoringByClassStore = writable<boolean>(false);
    return {
        useSettings: () => ({
            enforceColoringByClassStore: mocks.enforceColoringByClassStore
        })
    };
});

vi.mock('#lib/hooks/useCustomLabelColors.ts', async () => {
    const { writable } = await import('svelte/store');
    return {
        useCustomLabelColors: () => ({
            customColorsStore: writable({}),
            customLabelColorsStore: writable({}),
            colorVersion: writable(0),
            getCustomColor: () => undefined,
            setCustomColor: vi.fn(),
            hasCustomColor: () => false,
            deleteCustomColor: vi.fn(),
            clearCustomColors: vi.fn()
        })
    };
});

vi.mock('#lib/hooks/useAnnotationClassVisibility/useAnnotationClassVisibility.ts', async () => {
    const { writable } = await import('svelte/store');
    mocks.hiddenClassNamesStore = writable<string[]>([]);
    return {
        useAnnotationClassVisibility: () => ({
            hiddenClassNamesStore: mocks.hiddenClassNamesStore,
            toggleClassVisibility: mocks.toggleClassVisibility,
            isClassHidden: (label: string) => ({
                subscribe: (fn: (v: boolean) => void) => {
                    let hidden: string[] = [];
                    const unsub = mocks.hiddenClassNamesStore.subscribe((v) => {
                        hidden = v;
                        fn(hidden.includes(label));
                    });
                    return unsub;
                }
            })
        })
    };
});

const { includeUnannotatedSamples, setIncludeUnannotatedSamples } = useUnannotatedSamplesFilter();

const noAnnotationsRow: Annotation = {
    label_name: 'No annotations',
    current_count: 2,
    total_count: 3,
    selected: false,
    isNoAnnotationsRow: true
};

describe('LabelsMenu', () => {
    const twoLabels = writable<Annotation[]>([
        { label_name: 'car', current_count: 1, total_count: 1, selected: true },
        { label_name: 'person', current_count: 1, total_count: 1, selected: true }
    ]);
    const defaultProps = {
        annotationFilterRows: twoLabels,
        onToggleAnnotationFilter: vi.fn(),
        onSelectionChange: vi.fn()
    };

    beforeEach(() => {
        mocks.selectedCollectionIds.set([]);
        mocks.allSourcesHidden.set(false);
        mocks.enforceColoringByClassStore.set(false);
        mocks.hiddenClassNamesStore.set([]);
        mocks.toggleClassVisibility.mockReset();
        setIncludeUnannotatedSamples(false);
    });

    it('shows class color legends when only one source is selected', () => {
        mocks.selectedCollectionIds.set(['col-a']);
        render(LabelsMenu, defaultProps);
        expect(screen.getAllByTestId('label-color-legend')).toHaveLength(2);
    });

    it('hides class color legends when multiple sources are selected and enforce is disabled', () => {
        mocks.selectedCollectionIds.set(['col-a', 'col-b']);
        mocks.enforceColoringByClassStore.set(false);
        render(LabelsMenu, defaultProps);
        expect(screen.queryByTestId('label-color-legend')).not.toBeInTheDocument();
    });

    it('shows class color legends when multiple sources are selected and enforce is enabled', () => {
        mocks.selectedCollectionIds.set(['col-a', 'col-b']);
        mocks.enforceColoringByClassStore.set(true);
        render(LabelsMenu, defaultProps);
        expect(screen.getAllByTestId('label-color-legend')).toHaveLength(2);
    });

    it('renders a row for each annotation label', () => {
        render(LabelsMenu, defaultProps);
        expect(screen.getAllByTestId('labels-menu-item')).toHaveLength(2);
        expect(screen.getByText('car')).toBeInTheDocument();
        expect(screen.getByText('person')).toBeInTheDocument();
    });

    it('selects every class with "Select all"', async () => {
        const onSelectionChange = vi.fn();
        render(LabelsMenu, {
            ...defaultProps,
            onSelectionChange,
            annotationFilterRows: writable<Annotation[]>([
                { label_name: 'car', current_count: 1, total_count: 1, selected: true },
                { label_name: 'person', current_count: 1, total_count: 1, selected: false }
            ])
        });

        await userEvent.click(screen.getByRole('button', { name: 'Select all' }));

        expect(onSelectionChange).toHaveBeenCalledWith(['car', 'person']);
    });

    it('shows the no annotations row without a color legend or visibility toggle', () => {
        mocks.selectedCollectionIds.set(['col-a']);
        render(LabelsMenu, {
            ...defaultProps,
            showVisibilityToggle: true,
            annotationFilterRows: writable<Annotation[]>([
                noAnnotationsRow,
                { label_name: 'car', current_count: 1, total_count: 1, selected: false }
            ])
        });

        expect(screen.getByText('No annotations')).toBeInTheDocument();
        expect(screen.getByText('2 of 3')).toBeInTheDocument();
        expect(screen.getAllByTestId('label-color-legend')).toHaveLength(1);
        expect(screen.getAllByTestId('label-visibility-toggle')).toHaveLength(1);
    });

    it('toggles the no annotations filter, not a class named like its item', async () => {
        const onToggleAnnotationFilter = vi.fn();
        render(LabelsMenu, {
            ...defaultProps,
            onToggleAnnotationFilter,
            annotationFilterRows: writable<Annotation[]>([
                noAnnotationsRow,
                { label_name: 'no-annotations', total_count: 1, selected: false }
            ])
        });

        await userEvent.click(screen.getByRole('checkbox', { name: 'No annotations' }));
        expect(get(includeUnannotatedSamples)).toBe(true);
        expect(onToggleAnnotationFilter).not.toHaveBeenCalled();

        await userEvent.click(screen.getByRole('checkbox', { name: 'no-annotations' }));
        expect(onToggleAnnotationFilter).toHaveBeenCalledWith('no-annotations');
    });

    it('selects the no annotations row and the classes with "Select all"', async () => {
        const onSelectionChange = vi.fn();
        render(LabelsMenu, {
            ...defaultProps,
            onSelectionChange,
            annotationFilterRows: writable<Annotation[]>([
                noAnnotationsRow,
                { label_name: 'car', current_count: 1, total_count: 1, selected: false }
            ])
        });

        await userEvent.click(screen.getByRole('button', { name: 'Select all' }));

        expect(get(includeUnannotatedSamples)).toBe(true);
        expect(onSelectionChange).toHaveBeenCalledWith(['car']);
    });

    it('shows a zero count when the filter matches no annotations of a label', () => {
        render(LabelsMenu, {
            ...defaultProps,
            annotationFilterRows: writable<Annotation[]>([
                { label_name: 'dog', current_count: 0, total_count: 8, selected: false }
            ])
        });

        expect(screen.getByTestId('labels-menu-count')).toHaveTextContent('0 of 8');
    });

    it('explains the empty list when every annotation source is unchecked', () => {
        mocks.allSourcesHidden.set(true);
        render(LabelsMenu, { ...defaultProps, annotationFilterRows: writable<Annotation[]>([]) });

        expect(screen.getByTestId('labels-menu-no-sources')).toBeInTheDocument();
        expect(screen.queryByText(/No annotations yet/)).not.toBeInTheDocument();
    });

    it('points at labeling when the collection genuinely has no annotations', () => {
        render(LabelsMenu, { ...defaultProps, annotationFilterRows: writable<Annotation[]>([]) });

        expect(screen.getByText(/No annotations yet/)).toBeInTheDocument();
        expect(screen.queryByTestId('labels-menu-no-sources')).not.toBeInTheDocument();
    });

    it('shows visibility toggle buttons when showVisibilityToggle is true', () => {
        render(LabelsMenu, { ...defaultProps, showVisibilityToggle: true });
        expect(screen.getAllByTestId('label-visibility-toggle')).toHaveLength(2);
    });

    it('calls toggleClassVisibility when visibility button is clicked', async () => {
        render(LabelsMenu, { ...defaultProps, showVisibilityToggle: true });
        const [carToggle] = screen.getAllByTestId('label-visibility-toggle');
        await userEvent.click(carToggle);
        expect(mocks.toggleClassVisibility).toHaveBeenCalledWith('car');
    });

    it('shows EyeOff icon for hidden classes', () => {
        mocks.hiddenClassNamesStore.set(['car']);
        render(LabelsMenu, { ...defaultProps, showVisibilityToggle: true });
        expect(screen.getByLabelText('Show annotation class car')).toBeInTheDocument();
        expect(screen.getByLabelText('Hide annotation class person')).toBeInTheDocument();
    });
});
