<script lang="ts">
    import Settings2 from '@lucide/svelte/icons/settings-2';
    import { Button } from '#lib/components/ui/button/index.ts';
    import type { Snippet } from 'svelte';
    import * as Popover from '#lib/components/ui/popover/index.ts';
    import ProjectionSettingsFields from './ProjectionControls/ProjectionSettingsFields.svelte';
    import type { ProjectionSettings } from './projectionSettings';

    interface Props {
        settings: ProjectionSettings;
        onChange: (settings: ProjectionSettings) => void;
        onPlaybackToggle?: () => void;
        /** Controls shown above the overlay settings, such as the camera channel select. */
        filters?: Snippet;
    }

    let { settings, onChange, onPlaybackToggle, filters }: Props = $props();
    let open = $state(false);

    const preventSpaceActivation = (event: KeyboardEvent) => {
        if (event.code !== 'Space' || event.repeat) return;
        event.preventDefault();
        event.stopPropagation();
        onPlaybackToggle?.();
        (event.target as HTMLElement).blur();
        setTimeout(() => {
            (document.activeElement as HTMLElement | null)?.blur();
        }, 0);
    };

    const isInteractiveTarget = (target: EventTarget | null) =>
        target instanceof HTMLElement &&
        target.closest(
            'button, input, select, textarea, [role="button"], [role="combobox"], [role="slider"], [role="switch"], [contenteditable="true"]'
        ) !== null;

    const preventSpaceInPopover = (event: KeyboardEvent) => {
        if (isInteractiveTarget(event.target)) return;
        preventSpaceActivation(event);
    };
</script>

<Popover.Root bind:open>
    <Popover.Trigger>
        {#snippet child({ props })}
            <Button
                {...props}
                variant="ghost"
                size="xs"
                class="h-7 gap-1 px-2"
                title="Projection settings"
                aria-label="Projection settings"
                aria-expanded={open}
                onkeydown={preventSpaceActivation}
            >
                <Settings2 />
                Settings
            </Button>
        {/snippet}
    </Popover.Trigger>
    <Popover.Content
        class="max-h-[calc(100vh-2rem)] w-72 space-y-4 overflow-y-auto p-4"
        onkeydown={preventSpaceInPopover}
    >
        <div class="space-y-1">
            <h3 class="text-sm font-medium">Camera projection settings</h3>
            <p class="text-xs text-muted-foreground">Adjust the camera overlay visibility.</p>
        </div>
        {#if filters}
            <div class="border-b pb-4">{@render filters()}</div>
        {/if}
        <ProjectionSettingsFields {settings} {onChange} onKeydown={preventSpaceInPopover} />
    </Popover.Content>
</Popover.Root>
