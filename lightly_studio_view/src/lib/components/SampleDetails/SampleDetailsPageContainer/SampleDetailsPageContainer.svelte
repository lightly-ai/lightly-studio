<script lang="ts">
    import type { Snippet } from 'svelte';
    import type { HTMLAttributes } from 'svelte/elements';

    interface Props extends Omit<HTMLAttributes<HTMLDivElement>, 'class'> {
        children: Snippet;
    }

    const { children, ...rest }: Props = $props();
</script>

<div class="flex h-full w-full bg-card px-2 pb-2 pt-4" {...rest}>
    <div class="h-full w-full">
        {@render children()}
    </div>
</div>
