<script lang="ts">
    import { useDatasetSplitDialog } from '$lib/components/DatasetSplit/useDatasetSplitDialog';
    import { page } from '$app/state';
    import { Select, type SelectItem } from '$lib/components/Select';
    import { useClassifiersMenu } from '$lib/hooks/useClassifiers/useClassifiersMenu';
    import { useSamplingDialog } from '$lib/hooks/useSamplingDialog/useSamplingDialog';
    import { useExportDialog } from '$lib/hooks/useExportDialog/useExportDialog';
    import { useSettingsDialog } from '$lib/hooks/useSettingsDialog/useSettingsDialog';
    import { useOperatorsDialog } from '$lib/hooks/useOperatorsDialog/useOperatorsDialog';
    import { useTrainModelDialog } from '$lib/hooks/useTrainModelDialog/useTrainModelDialog';
    import { get } from 'svelte/store';
    import { useGlobalStorage } from '$lib/hooks';
    import SplitIcon from '@lucide/svelte/icons/split';
    import PuzzleIcon from '@lucide/svelte/icons/puzzle';
    import DownloadIcon from '@lucide/svelte/icons/download';
    import SettingsIcon from '@lucide/svelte/icons/settings';
    import BrainCircuitIcon from '@lucide/svelte/icons/brain-circuit';
    import WandSparklesIcon from '@lucide/svelte/icons/wand-sparkles';
    import MenuIcon from '@lucide/svelte/icons/menu';
    import CompassIcon from '@lucide/svelte/icons/compass';
    import DumbbellIcon from '@lucide/svelte/icons/dumbbell';

    import type { CollectionView } from '$lib/api/lightly_studio_local';
    import { hasMinimumRole } from '$lib/hooks/useAuth/hasMinimumRole';
    import type { LightlyEnterpriseSession } from '$lib/hooks/useAuth/getLightlyEnterpriseSession/getLightlyEnterpriseSession';

    interface Props {
        isImages?: boolean;
        isVideos?: boolean;
        isPointClouds?: boolean;
        hasEmbeddings?: boolean;
        collection: CollectionView;
        user?: LightlyEnterpriseSession['user'];
        showTour?: boolean;
        onShowTour?: () => void;
        /** Whether LightlyTrain is installed, so that a model can be trained. */
        showTraining?: boolean;
    }

    let {
        isImages = false,
        isVideos = false,
        isPointClouds = false,
        hasEmbeddings = false,
        collection,
        user,
        showTour = false,
        onShowTour,
        showTraining = false
    }: Props = $props();

    const { openDatasetSplitDialog } = useDatasetSplitDialog();
    const { openClassifiersMenu } = useClassifiersMenu();
    const { openSamplingDialog } = useSamplingDialog();
    const { filteredSampleCount } = useGlobalStorage();
    const { openExportDialog } = useExportDialog();
    const { openSettingsDialog } = useSettingsDialog();
    const { openOperatorsDialog } = useOperatorsDialog();
    const { openTrainModelDialog } = useTrainModelDialog();

    type MenuAction = SelectItem & { onSelect: () => void };

    const addAction = (items: MenuAction[], enabled: boolean, action: MenuAction) => {
        if (enabled) items.push(action);
    };

    const hasClassifier = $derived(isImages && hasEmbeddings);
    const hasSampling = $derived(isImages || isVideos || isPointClouds);
    const hasExport = $derived(
        collection.sample_type == 'image' ||
            collection.sample_type == 'video' ||
            collection.sample_type == 'video_frame' ||
            collection.sample_type == 'sequence'
    );

    const isEditor = $derived(hasMinimumRole(user?.role, 'editor'));

    const menuActions = $derived.by<MenuAction[]>(() => {
        const items: MenuAction[] = [];

        addAction(items, hasClassifier && isEditor, {
            value: 'menu-classifiers',
            label: 'Few Shot Classifier',
            icon: BrainCircuitIcon,
            testId: 'menu-classifiers',
            onSelect: openClassifiersMenu
        });

        addAction(items, hasSampling && isEditor, {
            value: 'menu-sampling',
            label: 'Sampling',
            icon: WandSparklesIcon,
            testId: 'menu-sampling',
            onSelect: () =>
                openSamplingDialog({
                    collection_id: page.params.collection_id!,
                    filtered_sample_count: get(filteredSampleCount)
                })
        });

        addAction(
            items,
            hasSampling && isEditor && ['image', 'video'].includes(collection.sample_type),
            {
                value: 'menu-dataset-split',
                label: 'Split dataset',
                icon: SplitIcon,
                testId: 'menu-dataset-split',
                onSelect: () => openDatasetSplitDialog(collection.collection_id)
            }
        );

        addAction(items, showTraining && isEditor && collection.sample_type === 'image', {
            value: 'menu-train-model',
            label: 'Train model',
            icon: DumbbellIcon,
            testId: 'menu-train-model',
            onSelect: openTrainModelDialog
        });

        addAction(items, isEditor, {
            value: 'menu-operators',
            label: 'Plugins',
            icon: PuzzleIcon,
            testId: 'menu-operators',
            onSelect: openOperatorsDialog
        });

        addAction(items, hasExport, {
            value: 'menu-export',
            label: 'Export',
            icon: DownloadIcon,
            testId: 'menu-export',
            onSelect: () => openExportDialog({ collectionId: collection.collection_id })
        });

        addAction(items, isEditor, {
            value: 'menu-settings',
            label: 'Settings',
            icon: SettingsIcon,
            testId: 'menu-settings',
            onSelect: openSettingsDialog
        });

        addAction(items, showTour && !!onShowTour, {
            value: 'menu-show-tour',
            label: 'Show tour',
            icon: CompassIcon,
            testId: 'menu-show-tour',
            onSelect: () => onShowTour?.()
        });

        return items;
    });

    let selectedValue = $state<string | undefined>(undefined);

    const handleValueChange = (value: string) => {
        const action = menuActions.find((item) => item.value === value);
        selectedValue = undefined;
        action?.onSelect();
    };
</script>

{#if menuActions.length > 0}
    <Select
        bind:value={selectedValue}
        triggerLabel="Menu"
        items={menuActions}
        hideSelectionMarker
        itemsAsLinks
        icon={MenuIcon}
        selectProps={{ 'aria-label': 'Menu' }}
        onValueChange={handleValueChange}
        variant="ghost"
        class="nav-button menu-trigger w-[100px]"
        testId="menu-trigger"
    />
{/if}
