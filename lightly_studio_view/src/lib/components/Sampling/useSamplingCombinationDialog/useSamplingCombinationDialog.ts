import { derived, fromStore, get, writable, type Readable } from 'svelte/store';
import { useGlobalStorage } from '$lib/hooks';
import { useSamplingDialog } from '$lib/hooks/useSamplingDialog/useSamplingDialog';
import { isStrategyInstanceValid, type StrategyInstance } from '$lib/hooks/useStrategyBuilder';
import { useSubmitCombinationSelection } from '$lib/hooks/useSubmitCombinationSelection/useSubmitCombinationSelection';
import { useTags } from '$lib/hooks/useTags/useTags';
import { useSamplingAvailability } from './useSamplingAvailability';
import { useSelectionFilter } from './useSelectionFilter';

interface UseSamplingCombinationDialogParams {
    getCollectionId: () => string;
    getIsVideoCollection: () => boolean;
    getIsSequenceCollection?: () => boolean;
    instances: Readable<StrategyInstance[]>;
    onSubmitSuccess: () => void;
}

function computePercentage(count: number, total: number): number {
    return total > 0 ? Math.round((count / total) * 100) : 0;
}

export function useSamplingCombinationDialog({
    getCollectionId,
    getIsVideoCollection,
    getIsSequenceCollection,
    instances,
    onSubmitSuccess
}: UseSamplingCombinationDialogParams) {
    const tagList = useTags({
        collection_id: getCollectionId()
    });

    const { tags, loadTags, setTagSelected } = tagList;
    const { filteredSampleCount, textEmbedding } = useGlobalStorage();
    const search = fromStore(textEmbedding);
    const hasSimilaritySearch = () => !!search.current?.embedding.length;
    const { closeSamplingDialog, markSubmitted } = useSamplingDialog();
    const { buildSelectionFilter } = useSelectionFilter(
        getIsVideoCollection,
        getIsSequenceCollection
    );

    const closeAfterSubmit = () => {
        markSubmitted();
        closeSamplingDialog();
    };

    const { isSubmitting, loadingMessage, submit } = useSubmitCombinationSelection({
        tags,
        setTagSelected,
        loadTags,
        closeSelectionDialog: closeAfterSubmit,
        filteredSampleCount
    });

    const nSamplesToSelect = writable<number | null>(10);
    const userEnteredPercentage = writable<{ value: number; basis: number | null } | null>(null);
    const selectionResultTagName = writable('');
    const preselectedTagId = writable<string | undefined>();

    const tag = fromStore(preselectedTagId);
    const total = fromStore(filteredSampleCount);
    const availability = useSamplingAvailability(
        getCollectionId,
        () => ({ filter: buildSelectionFilter(), similarity_search: hasSimilaritySearch() }),
        () => tag.current,
        () => total.current
    );

    const percentageToSelect = derived(
        [nSamplesToSelect, availability, userEnteredPercentage],
        ([$n, { status, count }, $userPct]) => {
            if ($n === null || count === null) return null;
            if ($userPct && $userPct.basis === (status === 'idle' ? null : count))
                return $userPct.value;
            return computePercentage($n, count);
        }
    );
    function updateAbsolute(count: number) {
        if (!Number.isFinite(count)) {
            nSamplesToSelect.set(null);
            userEnteredPercentage.set(null);
            return;
        }
        nSamplesToSelect.set(count);
        userEnteredPercentage.set(null); // let percentage re-derive from count
    }

    function updatePercentage(percentage: number) {
        if (!Number.isFinite(percentage)) {
            nSamplesToSelect.set(null);
            userEnteredPercentage.set(null);
            return;
        }
        const { status, count: total } = get(availability);
        if (total === null) return;
        const result = total > 0 ? Math.round((percentage / 100) * total) : 0;
        nSamplesToSelect.set(result);
        // A grid refresh preserves the typed percentage until a selected tag changes the basis.
        userEnteredPercentage.set({ value: percentage, basis: status === 'idle' ? null : total });
    }

    const noSamples = derived(filteredSampleCount, ($count) => $count === 0);

    const notEnoughSamples = derived(
        [availability, nSamplesToSelect, noSamples],
        ([{ count }, $n, $empty]) => !$empty && count !== null && $n !== null && $n > count
    );

    const sampleCountLabel = derived(
        filteredSampleCount,
        ($count) => `${$count} ${$count === 1 ? 'sample' : 'samples'}`
    );

    const isFormValid = derived(
        [instances, nSamplesToSelect, selectionResultTagName, availability],
        ([$instances, $n, $name, { count }]) =>
            count !== null &&
            $instances.length > 0 &&
            $instances.every(isStrategyInstanceValid) &&
            $n !== null &&
            $n > 0 &&
            $name.trim().length > 0
    );

    const createButtonTooltip = derived(
        [instances, nSamplesToSelect, selectionResultTagName],
        ([$instances, $n, $name]) => {
            if ($instances.length === 0) return 'Add at least 1 strategy to create a selection.';
            if (!$instances.every(isStrategyInstanceValid))
                return 'Complete the required fields in all strategies.';
            if ($n === null || $n <= 0) return 'Enter a number of samples greater than 0.';
            if ($name.trim().length === 0) return 'Enter a tag name.';
            return '';
        }
    );

    function resetForm() {
        onSubmitSuccess();
        nSamplesToSelect.set(10);
        userEnteredPercentage.set(null); // let percentage re-derive from count
        selectionResultTagName.set('');
        preselectedTagId.set(undefined);
    }

    async function submitSelection() {
        const success = await submit({
            collectionId: getCollectionId(),
            isVideoCollection: getIsVideoCollection(),
            instances: get(instances),
            nSamplesToSelect: get(nSamplesToSelect) ?? 0,
            selectionResultTagName: get(selectionResultTagName),
            selectionFilter: buildSelectionFilter(),
            similaritySearch: hasSimilaritySearch() || undefined,
            preselectedTagId: get(preselectedTagId)
        });
        if (success) resetForm();
    }

    function handleFormSubmit(event: Event) {
        event.preventDefault();
        if (!get(isFormValid) || get(notEnoughSamples) || get(noSamples) || get(isSubmitting))
            return;
        void submitSelection();
    }

    return {
        tagList,
        tags,
        nSamplesToSelect,
        availability,
        percentageToSelect,
        updateAbsolute,
        updatePercentage,
        selectionResultTagName,
        preselectedTagId,
        filteredSampleCount,
        noSamples,
        notEnoughSamples,
        sampleCountLabel,
        isFormValid,
        createButtonTooltip,
        isSubmitting,
        loadingMessage,
        handleFormSubmit
    };
}
