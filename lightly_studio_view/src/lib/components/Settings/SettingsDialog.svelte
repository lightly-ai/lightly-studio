<script lang="ts">
    import { Button } from '#lib/components/index.ts';
    import * as Dialog from '#lib/components/ui/dialog/index.ts';
    import { useSettings } from '#lib/hooks/useSettings.ts';
    import { useSettingsDialog } from '#lib/hooks/useSettingsDialog/useSettingsDialog.ts';
    import { SettingsDialogState } from './settingsDialogState.svelte';
    import { SettingsTabs } from './SettingsTabs';

    const { settingsStore, saveSettings } = useSettings();
    const { isSettingsDialogOpen, openSettingsDialog, closeSettingsDialog } = useSettingsDialog();

    const dialogState = new SettingsDialogState();
    let activeTab = $state('shortcuts');

    // Hydrate form state each time the dialog opens.
    let wasDialogOpen = false;
    $effect(() => {
        if ($isSettingsDialogOpen && !wasDialogOpen) {
            dialogState.hydrate($settingsStore);
            activeTab = 'shortcuts';
        }
        wasDialogOpen = $isSettingsDialogOpen;
    });

    function setOpen(isOpen: boolean) {
        if (isOpen) {
            openSettingsDialog();
        } else {
            closeSettingsDialog();
            dialogState.clearRecording();
        }
    }

    async function handleFormSubmit(event: Event) {
        event.preventDefault();
        dialogState.isSaving = true;
        dialogState.clearRecording();

        try {
            await saveSettings(dialogState.getSavePayload());
            setOpen(false);
        } catch (error) {
            console.error('Error saving settings:', error);
        } finally {
            dialogState.isSaving = false;
        }
    }
</script>

<!-- Record in the capture phase, so that Escape stops before Bits UI closes the dialog. -->
<svelte:document
    onkeydowncapture={(e) => {
        if ($isSettingsDialogOpen) dialogState.handleKeyDown(e);
    }}
    onkeydown={(e) => {
        // Keep keys from the app shortcuts on window.
        if ($isSettingsDialogOpen && e.key !== 'Escape') e.stopPropagation();
    }}
/>

<Dialog.Root open={$isSettingsDialogOpen} onOpenChange={(isOpen) => setOpen(isOpen)}>
    <Dialog.Portal>
        <Dialog.Overlay />
        <Dialog.Content
            class="flex h-[600px] max-h-[85vh] flex-col gap-0 border-border bg-background p-0 dark:[color-scheme:dark] sm:max-w-[760px]"
        >
            <form onsubmit={handleFormSubmit} class="flex min-h-0 flex-1 flex-col">
                <Dialog.Header class="px-6 pt-6">
                    <Dialog.Title class="text-foreground">Settings</Dialog.Title>
                    <Dialog.Description class="sr-only">
                        Configure your application preferences.
                    </Dialog.Description>
                </Dialog.Header>

                <SettingsTabs bind:value={activeTab} {dialogState} />

                <Dialog.Footer
                    class="flex-row items-center justify-end space-x-2 border-t border-border px-6 py-4"
                >
                    {#if activeTab === 'annotation-classes'}
                        <p class="mr-auto text-xs text-muted-foreground">
                            Changes to annotation classes save immediately.
                        </p>
                    {:else if activeTab === 'annotation-sources'}
                        <p class="mr-auto text-xs text-muted-foreground">
                            Changes to annotation sources save immediately.
                        </p>
                    {/if}
                    <Button
                        variant="outline"
                        buttonProps={{ type: 'button', onclick: () => setOpen(false) }}
                    >
                        Cancel
                    </Button>
                    <Button
                        variant="default"
                        buttonProps={{ type: 'submit' }}
                        isPending={dialogState.isSaving}
                        disabledReason={dialogState.hasChanges ? undefined : 'No changes to save'}
                    >
                        {dialogState.isSaving ? 'Saving...' : 'Save changes'}
                    </Button>
                </Dialog.Footer>
            </form>
        </Dialog.Content>
    </Dialog.Portal>
</Dialog.Root>
