<script lang="ts">
    import * as Popover from '#lib/components/ui/popover/index.ts';
    import MoreHorizontal from '@lucide/svelte/icons/more-horizontal';
    import WandSparkles from '@lucide/svelte/icons/wand-sparkles';
    import Pencil from '@lucide/svelte/icons/pencil';
    import Trash2 from '@lucide/svelte/icons/trash-2';
    import type { TagView } from '#lib/services/types.ts';
    import { Button } from '#lib/components/index.ts';

    const actionButtonClass =
        'w-full justify-start gap-2 rounded-sm px-2 py-1.5 text-sm font-normal text-foreground';
    const defaultActionButtonClass = `${actionButtonClass} hover:bg-accent`;
    const destructiveActionButtonClass = `${actionButtonClass} hover:bg-destructive hover:text-destructive-foreground`;

    let {
        tag,
        open,
        deletingTagId,
        renamingTagId,
        onOpenChange,
        onCloseAutoFocus,
        onSample,
        onRename,
        onDelete
    }: {
        tag: TagView;
        open: boolean;
        deletingTagId: string | null;
        renamingTagId: string | null;
        onOpenChange: (open: boolean) => void;
        onCloseAutoFocus: (event: Event) => void;
        onSample?: (tagId: string) => void;
        onRename: (tag: TagView, event: MouseEvent) => void;
        onDelete: (tag: TagView, event: MouseEvent) => void;
    } = $props();
</script>

<Popover.Root {open} onOpenChange={(o) => onOpenChange(o)}>
    <Popover.Trigger
        class="inline-flex size-7 shrink-0 items-center justify-center rounded-md hover:bg-accent hover:text-accent-foreground disabled:pointer-events-none disabled:opacity-50"
        aria-label={`Open actions for tag ${tag.name}`}
        data-testid={`tag-actions-trigger-${tag.tag_id}`}
        disabled={deletingTagId === tag.tag_id || renamingTagId === tag.tag_id}
        onclick={(event: MouseEvent) => {
            event.stopPropagation();
        }}
    >
        <MoreHorizontal />
    </Popover.Trigger>
    <Popover.Content
        class={onSample ? 'w-64 p-1' : 'w-40 p-1'}
        align="end"
        {onCloseAutoFocus}
        onclick={(event: MouseEvent) => {
            event.stopPropagation();
        }}
    >
        {#if onSample}
            <Button
                icon={WandSparkles}
                buttonProps={{
                    type: 'button',
                    class: defaultActionButtonClass,
                    disabled: deletingTagId !== null || renamingTagId !== null,
                    onclick: () => onSample?.(tag.tag_id)
                }}
            >
                Filter to this tag and sample
            </Button>
        {/if}
        <Button
            icon={Pencil}
            buttonProps={{
                type: 'button',
                class: defaultActionButtonClass,
                'data-testid': `rename-tag-${tag.tag_id}`,
                disabled: deletingTagId !== null || renamingTagId !== null,
                onclick: (event: MouseEvent) => {
                    onRename(tag, event);
                }
            }}
        >
            Rename tag
        </Button>
        <Button
            icon={Trash2}
            isPending={deletingTagId === tag.tag_id}
            buttonProps={{
                type: 'button',
                class: destructiveActionButtonClass,
                'data-testid': `delete-tag-${tag.tag_id}`,
                disabled: deletingTagId !== null || renamingTagId !== null,
                onclick: (event: MouseEvent) => {
                    void onDelete(tag, event);
                }
            }}
        >
            {deletingTagId === tag.tag_id ? 'Deleting...' : 'Delete tag'}
        </Button>
    </Popover.Content>
</Popover.Root>
