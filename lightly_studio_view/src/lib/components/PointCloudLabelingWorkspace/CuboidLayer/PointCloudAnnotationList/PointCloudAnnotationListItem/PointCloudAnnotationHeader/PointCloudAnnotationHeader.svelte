<script lang="ts">
    import ChevronDown from '@lucide/svelte/icons/chevron-down';
    import Trash2 from '@lucide/svelte/icons/trash-2';
    import PointCloudAnnotationLabel from '#lib/components/PointCloudLabelingWorkspace/CuboidLayer/PointCloudAnnotationDetails/PointCloudAnnotationLabel/index.ts';
    import AnnotationLockButton from '#lib/components/PointCloudLabelingWorkspace/CuboidLayer/PointCloudAnnotationList/AnnotationLockButton/index.ts';
    import AnnotationVisibilityButton from '../../AnnotationVisibilityButton';
    import { Typography } from '#lib/components/Typography/index.ts';
    import { Tooltip } from '#lib/components/ui/tooltip/index.ts';
    import { Button } from '#lib/components/ui/button/index.ts';
    import { cn } from '#lib/utils/index.ts';

    interface Props {
        collectionId: string;
        color: string;
        className: string;
        trackNumber: number | null;
        isSelected: boolean;
        editable: boolean;
        onToggle: () => void;
        onLabelChange?: (className: string) => void;
        onDelete?: () => void;
        isHidden?: boolean;
        /** True while the source is hidden; only the source toggle shows the row again. */
        isVisibilityLocked?: boolean;
        onToggleVisibility?: () => void;
        isLocked?: boolean;
        /** Locks or unlocks the annotation; the lock button is omitted without it. */
        onToggleLock?: () => void;
    }

    let {
        collectionId,
        color,
        className,
        trackNumber,
        isSelected,
        editable,
        onToggle,
        onLabelChange,
        onDelete,
        isHidden = false,
        isVisibilityLocked = false,
        onToggleVisibility,
        isLocked = false,
        onToggleLock
    }: Props = $props();
</script>

{#snippet colorSwatch()}
    <span class="size-3 shrink-0 rounded-sm" style="background-color: {color}" aria-hidden="true"
    ></span>
{/snippet}

<div class="flex w-full items-center">
    {#if editable}
        <div class="relative flex min-w-0 flex-1 items-center gap-2 py-1.5 pl-2">
            <Button
                type="button"
                variant="ghost"
                class="absolute inset-0 h-full w-full rounded-none p-0 hover:bg-transparent"
                onclick={onToggle}
                aria-expanded={isSelected}
                aria-label="Toggle annotation details"
                data-testid="point-cloud-annotation-list-row"
            />
            {@render colorSwatch()}
            <div class="pointer-events-auto relative min-w-0 flex-1">
                <PointCloudAnnotationLabel
                    {collectionId}
                    currentLabel={className}
                    onSelect={(className) => onLabelChange?.(className)}
                />
            </div>
            {#if trackNumber != null}
                <Typography variant="body2" className="shrink-0 text-muted-foreground">
                    #{trackNumber}
                </Typography>
            {/if}
        </div>
    {:else}
        <button
            type="button"
            class="flex min-w-0 flex-1 items-center gap-2 py-2 pl-2 text-left"
            title={className}
            onclick={onToggle}
            aria-expanded={isSelected}
            data-testid="point-cloud-annotation-list-row"
        >
            {@render colorSwatch()}
            <Typography variant="body2" className="flex-1 truncate">{className}</Typography>
            {#if trackNumber != null}
                <Typography variant="body2" className="shrink-0 text-muted-foreground">
                    #{trackNumber}
                </Typography>
            {/if}
        </button>
    {/if}
    {#if onToggleVisibility}
        <AnnotationVisibilityButton
            noun="annotation"
            {isHidden}
            disabled={isVisibilityLocked}
            onToggle={onToggleVisibility}
        />
    {/if}
    {#if onToggleLock}
        <AnnotationLockButton {isLocked} onToggle={onToggleLock} />
    {/if}
    {#if onDelete}
        <Tooltip content="Delete annotation">
            <Button
                variant="ghost"
                size="icon"
                class="h-7 w-7 shrink-0 text-muted-foreground hover:text-destructive"
                onclick={onDelete}
                aria-label="Delete annotation"
                data-testid="point-cloud-annotation-delete-button"
            >
                <Trash2 class="size-4 shrink-0" />
            </Button>
        </Tooltip>
    {/if}
    <button
        type="button"
        class="shrink-0 px-1.5 py-2"
        onclick={onToggle}
        aria-expanded={isSelected}
        aria-label="Toggle annotation details"
    >
        <ChevronDown
            class={cn(
                'size-4 shrink-0 text-muted-foreground transition-transform',
                isSelected && 'rotate-180'
            )}
        />
    </button>
</div>
