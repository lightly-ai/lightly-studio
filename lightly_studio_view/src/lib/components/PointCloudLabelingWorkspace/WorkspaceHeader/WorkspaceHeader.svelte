<script lang="ts">
    import { page } from '$app/state';
    import WorkspaceBreadcrumb from './WorkspaceBreadcrumb.svelte';
    import { SampleType } from '#lib/api/lightly_studio_local/index.ts';
    import { BreadcrumbHeaderActions } from '#lib/components/index.ts';
    import { useExportDialog } from '#lib/hooks/index.ts';
    import { WorkspaceLayoutToggles, type LayoutToggle } from '../WorkspaceLayoutToggles';
    import type { WorkspaceCrumb } from '../types';
    import { ExtensionSlot } from '#lib/extensions/index.ts';

    /** Inputs and callbacks for workspace header. */
    interface Props {
        /** Sequence displayed by the labeling workspace. */
        sequenceId: string;
        /** Dataset -> collection -> sample path of the point cloud being labeled. */
        sourcePath?: readonly WorkspaceCrumb[];
        /** Icon toggles that show or hide the workspace panels. */
        layoutToggles?: readonly LayoutToggle[];
        /** Shows or hides the panel with the given toggle id. */
        onToggleLayout?: (id: string) => void;
        /** Href of a sequence in this screen. Without it, the header actions slot does not render. */
        toSampleHref?: (sampleId: string) => string;
    }

    let {
        sequenceId,
        sourcePath = [],
        layoutToggles = [],
        onToggleLayout = () => {},
        toSampleHref
    }: Props = $props();

    const { openExportDialog } = useExportDialog();
    const collectionId = $derived(page.params.collection_id ?? '');
    // A sequence that opens from a group has the group collection, which has no export.
    const canExport = $derived(page.data.collection?.sample_type === SampleType.SEQUENCE);
</script>

<header
    class="flex shrink-0 items-center justify-between gap-2 border-b pb-2"
    data-testid="workspace-header"
>
    <div class="min-w-0 overflow-hidden">
        <ExtensionSlot name="sample.details.breadcrumb" props={{ sampleId: sequenceId }}>
            <WorkspaceBreadcrumb {sequenceId} {sourcePath} />
        </ExtensionSlot>
    </div>
    <div class="flex shrink-0 items-center gap-1">
        {#if toSampleHref}
            <ExtensionSlot
                name="sample.details.header-actions"
                props={{ sampleId: sequenceId, toSampleHref }}
            />
        {/if}
        <BreadcrumbHeaderActions
            {collectionId}
            onExport={canExport ? () => openExportDialog({ collectionId }) : undefined}
        />
        {#if layoutToggles.length > 0}
            <WorkspaceLayoutToggles toggles={layoutToggles} onToggle={onToggleLayout} />
        {/if}
        <ExtensionSlot name="sequence.header.toggle" props={{ sequenceId }} />
    </div>
</header>
<!-- Hidden when the slot renders nothing, so it takes no space. The notice controls handle their
     keys themselves. Keyed, so the lock of the previous sequence never applies to the next one. -->
<div class="my-2 shrink-0 empty:hidden" data-ignore-shortcuts>
    {#key sequenceId}
        <ExtensionSlot name="sample.details.notice" props={{ sampleId: sequenceId }} />
    {/key}
</div>
