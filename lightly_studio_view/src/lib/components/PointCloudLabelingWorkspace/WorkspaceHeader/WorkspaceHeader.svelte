<script lang="ts">
    import { page } from '$app/state';
    import Maximize2 from '@lucide/svelte/icons/maximize-2';
    import Minimize2 from '@lucide/svelte/icons/minimize-2';
    import WorkspaceBreadcrumb from './WorkspaceBreadcrumb.svelte';
    import { SampleType } from '#lib/api/lightly_studio_local/index.ts';
    import { Button } from '#lib/components/index.ts';
    import BreadcrumbHeaderActions from '#lib/components/SampleDetails/BreadcrumbHeaderActions/BreadcrumbHeaderActions.svelte';
    import { useExportDialog } from '#lib/hooks/index.ts';
    import { WorkspaceLayoutToggles, type LayoutToggle } from '../WorkspaceLayoutToggles';
    import type { WorkspaceCrumb } from '../types';
    import { ExtensionSlot } from '#lib/extensions/index.ts';
    import { registry } from '#lib/extensions/registry.ts';

    /** Inputs and callbacks for workspace header. */
    interface Props {
        /** Sequence displayed by the labeling workspace. */
        sequenceId: string;
        /** Dataset -> collection -> sample path of the point cloud being labeled. */
        sourcePath?: readonly WorkspaceCrumb[];
        /** Whether the workspace container is in browser fullscreen mode. */
        isFullscreen: boolean;
        /** Enters or leaves browser fullscreen mode. */
        onToggleFullscreen: () => void;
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
        isFullscreen,
        onToggleFullscreen,
        layoutToggles = [],
        onToggleLayout = () => {},
        toSampleHref
    }: Props = $props();

    const { openExportDialog } = useExportDialog();
    const collectionId = $derived(page.params.collection_id ?? '');
    // A sequence that opens from a group has the group collection, which has no export.
    const canExport = $derived(page.data.collection?.sample_type === SampleType.SEQUENCE);

    const hasToggles = $derived(
        layoutToggles.length > 0 || (registry['sequence.header.toggle']?.length ?? 0) > 0
    );
</script>

<header
    class="flex shrink-0 items-center justify-between gap-2 border-b pb-2"
    data-testid="workspace-header"
>
    <div class="min-w-0">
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
        {#if !isFullscreen}
            <BreadcrumbHeaderActions
                {collectionId}
                onExport={canExport ? () => openExportDialog({ collectionId }) : undefined}
            />
        {/if}
        {#if layoutToggles.length > 0}
            <WorkspaceLayoutToggles toggles={layoutToggles} onToggle={onToggleLayout} />
        {/if}
        <ExtensionSlot name="sequence.header.toggle" props={{ sequenceId }} />
        {#if hasToggles}
            <div class="mx-1 h-5 w-px bg-border"></div>
        {/if}
        <Button
            variant="ghost"
            icon={isFullscreen ? Minimize2 : Maximize2}
            ariaLabel={isFullscreen ? 'Exit fullscreen' : 'Enter fullscreen'}
            buttonProps={{ onclick: onToggleFullscreen, size: 'sm', class: 'h-8 w-8 p-0' }}
        />
    </div>
</header>
<!-- Hidden when the slot renders nothing, so it takes no space. The notice controls handle their
     keys themselves. Keyed, so the lock of the previous sequence never applies to the next one. -->
<div class="my-2 shrink-0 empty:hidden" data-ignore-shortcuts>
    {#key sequenceId}
        <ExtensionSlot name="sample.details.notice" props={{ sampleId: sequenceId }} />
    {/key}
</div>
