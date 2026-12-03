<script lang="ts">
    /** Settings button with a menu that has one submenu: playback speed. */
    import { applyPlaybackRateLabels } from '../../VideoPlayer.helpers';

    const id = $props.id();
    const triggerId = `${id}-settings-trigger`;
    const menuId = `${id}-settings-menu`;
    const speedMenuId = `${id}-speed-menu`;
</script>

<button
    commandfor={menuId}
    class="media-button media-settings-menu-trigger video-controls-settings-button"
    id={triggerId}
    aria-label="Settings"
>
    <media-icon name="gear" class="media-button-icon-base media-settings-menu-trigger-icon"
    ></media-icon>
    <media-text class="media-settings-menu-trigger-label" token="menu.settings">
        Settings
    </media-text>
</button>
<media-tooltip
    trigger={triggerId}
    side="top"
    class="media-popup media-popup-safe-area media-popup-transition media-popup-surface media-tooltip"
>
    <media-text token="menu.settings">Settings</media-text>
</media-tooltip>
<media-menu
    side="top"
    align="center"
    class="media-popup media-popup-surface media-menu-popup media-menu-resizable-popup"
    id={menuId}
>
    <media-menu-content class="media-menu-content">
        <media-menu-item commandfor={speedMenuId} class="media-menu-trigger-item">
            <media-icon name="speed" class="media-menu-trigger-item-icon"></media-icon>
            <media-text token="menu.speed">Speed</media-text>
            <span class="media-menu-hint">
                <span data-part="value" class="media-menu-hint-label"></span>
                <media-icon name="chevron" class="media-menu-forward-chevron"></media-icon>
            </span>
        </media-menu-item>
        <media-menu-content class="media-menu-content" id={speedMenuId}>
            <media-menu-item class="media-menu-back-item">
                <media-icon name="chevron" class="media-menu-back-chevron"></media-icon>
                <media-text token="menu.speed">Speed</media-text>
            </media-menu-item>
            <media-menu-separator class="media-menu-separator"></media-menu-separator>
            <media-playback-rate-radio-group
                class="media-menu-radio-group"
                {@attach applyPlaybackRateLabels}
            >
                <template>
                    <media-menu-radio-item class="media-menu-radio-item">
                        <span data-part="label"></span>
                        <media-menu-item-indicator force-mount class="media-menu-item-indicator">
                            <media-icon name="check" class="media-menu-radio-item-icon"
                            ></media-icon>
                        </media-menu-item-indicator>
                    </media-menu-radio-item>
                </template>
            </media-playback-rate-radio-group>
        </media-menu-content>
    </media-menu-content>
</media-menu>
