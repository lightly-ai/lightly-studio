<script lang="ts">
    import { Select } from '#lib/components/Select/index.ts';
    import type { SettingsDialogState } from '../settingsDialogState.svelte';
    import { SettingsFieldRow } from '../SettingsFieldRow';
    import { SettingsGroup } from '../SettingsGroup';
    import { SettingsSwitchRow } from '../SettingsSwitchRow';

    interface Props {
        dialogState: Pick<
            SettingsDialogState,
            'gridViewRendering' | 'gridViewThumbnailQuality' | 'imageInterpolation' | 'isSaving'
        >;
    }

    const { dialogState }: Props = $props();
</script>

<div class="space-y-8">
    <SettingsGroup title="Grid view">
        <SettingsFieldRow
            id="grid-view-rendering"
            label="Image fit"
            description="Cover crops images to fill each cell. Contain shows the whole image."
        >
            <Select
                class="w-36"
                disabled={dialogState.isSaving}
                items={[
                    { value: 'cover', label: 'Cover' },
                    { value: 'contain', label: 'Contain' }
                ]}
                value={dialogState.gridViewRendering}
                selectProps={{ id: 'grid-view-rendering' }}
                onValueChange={(v) =>
                    (dialogState.gridViewRendering = v as typeof dialogState.gridViewRendering)}
            />
        </SettingsFieldRow>
        <SettingsFieldRow
            id="grid-view-thumbnail-quality"
            label="Thumbnail quality"
            description="High loads copies resized to the cell size. Original loads the full files."
        >
            <Select
                class="w-36"
                disabled={dialogState.isSaving}
                items={[
                    { value: 'raw', label: 'Original' },
                    { value: 'high', label: 'High' }
                ]}
                value={dialogState.gridViewThumbnailQuality}
                selectProps={{ id: 'grid-view-thumbnail-quality' }}
                onValueChange={(v) =>
                    (dialogState.gridViewThumbnailQuality =
                        v as typeof dialogState.gridViewThumbnailQuality)}
            />
        </SettingsFieldRow>
    </SettingsGroup>
    <SettingsGroup title="Images">
        <SettingsSwitchRow
            id="image-interpolation"
            label="Image interpolation"
            description="Smooth images when they are scaled. Turn off to see individual pixels."
            bind:checked={dialogState.imageInterpolation}
            disabled={dialogState.isSaving}
        />
    </SettingsGroup>
</div>
