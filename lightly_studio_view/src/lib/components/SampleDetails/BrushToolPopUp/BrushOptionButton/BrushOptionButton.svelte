<script lang="ts">
    import type { Snippet } from 'svelte';

    interface Props {
        label: string;
        title?: string;
        isActive: boolean;
        onclick: () => void;
        children: Snippet;
    }

    const { label, title, isActive, onclick, children }: Props = $props();
</script>

<button
    aria-label={label}
    aria-pressed={isActive}
    {title}
    class="
        flex h-9 w-12 items-center justify-center transition
        {isActive ? 'bg-primary/20 text-primary' : 'text-muted-foreground hover:bg-muted'}
    "
    {onclick}
>
    {@render children()}
</button>
