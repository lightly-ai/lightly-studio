<script lang="ts">
    import type { Snippet } from 'svelte';
    import { cn } from '#lib/utils/index.ts';

    interface Props {
        label: string;
        title?: string;
        isActive: boolean;
        disabled?: boolean;
        onclick: () => void;
        class?: string;
        children: Snippet;
    }

    const {
        label,
        title,
        isActive,
        disabled = false,
        onclick,
        class: className,
        children
    }: Props = $props();
</script>

<!-- Opted out of the Space pan, so Space presses the focused button. -->
<button
    data-ignore-space-shortcut
    aria-label={label}
    aria-pressed={isActive}
    {title}
    {disabled}
    class={cn(
        'flex h-9 min-w-12 items-center justify-center px-2 text-sm transition',
        'disabled:cursor-not-allowed disabled:opacity-50',
        isActive ? 'bg-primary/20 text-primary' : 'text-muted-foreground hover:bg-muted',
        className
    )}
    {onclick}
>
    {@render children()}
</button>
