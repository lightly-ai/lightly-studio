import type { SettingView } from '#lib/api/lightly_studio_local/index.ts';
import { describe, expect, it } from 'vitest';
import {
    createSettingsDialogFormState,
    createSettingsSavePayload,
    normalizeShortcutKey,
    SettingsDialogState
} from './settingsDialogState.svelte';

type ShortcutKeyboardEvent = Parameters<typeof normalizeShortcutKey>[0];

const TEST_SETTINGS: SettingView = {
    setting_id: '00000000-0000-0000-0000-000000000000',
    grid_view_sample_rendering: 'contain',
    grid_view_thumbnail_quality: 'raw',
    image_interpolation: true,
    key_hide_annotations: 'v',
    key_go_back: 'Escape',
    key_toggle_edit_mode: 'e',
    show_annotation_text_labels: false,
    show_sample_filenames: false,
    show_bounding_boxes_for_segmentation: true,
    enforce_coloring_by_class: false,
    show_annotation_card: true,
    created_at: new Date(),
    updated_at: new Date(),
    key_toolbar_selection: 's',
    key_toolbar_drag: 'd',
    key_toolbar_bounding_box: 'b',
    key_toolbar_segmentation_mask: 'm',
    key_toolbar_polygon: 'k',
    key_toolbar_brush: 'r',
    key_toolbar_eraser: 'x',
    key_previous_camera: '[',
    key_next_camera: ']',
    key_point_cloud_select: 'q',
    key_point_cloud_create_cuboid: 'c',
    key_point_cloud_spray_cuboid: 'b'
};

describe('createSettingsDialogFormState', () => {
    it('maps all settings fields to form state', () => {
        expect(createSettingsDialogFormState(TEST_SETTINGS)).toEqual({
            shortcutSettings: {
                hideAnnotations: 'v',
                toggleEditMode: 'e',
                keyToolbarSelection: 's',
                keyToolbarDrag: 'd',
                keyToolbarBoundingBox: 'b',
                keyToolbarSegmentationMask: 'm',
                keyToolbarSlic: 'a',
                keyToolbarPolygon: 'k',
                keyToolbarBrush: 'r',
                keyToolbarEraser: 'x',
                keyPreviousCamera: '[',
                keyNextCamera: ']',
                keyPointCloudSelect: 'q',
                keyPointCloudCreateCuboid: 'c',
                keyPointCloudSprayCuboid: 'b'
            },
            gridViewRendering: 'contain',
            gridViewThumbnailQuality: 'raw',
            imageInterpolation: true,
            showAnnotationTextLabels: false,
            showBoundingBoxesForSegmentation: true,
            enforceColoringByClass: false,
            showAnnotationCard: true
        });
    });
});

describe('createSettingsSavePayload', () => {
    it('creates the exact save payload shape', () => {
        expect(
            createSettingsSavePayload({
                shortcutSettings: {
                    hideAnnotations: 'h',
                    toggleEditMode: 't',
                    keyToolbarSelection: 'a',
                    keyToolbarDrag: 'g',
                    keyToolbarBoundingBox: 'q',
                    keyToolbarSegmentationMask: 'w',
                    keyToolbarSlic: 'f',
                    keyToolbarPolygon: 'k',
                    keyToolbarBrush: 'p',
                    keyToolbarEraser: 'o',
                    keyPreviousCamera: ',',
                    keyNextCamera: '.',
                    keyPointCloudSelect: 'z',
                    keyPointCloudCreateCuboid: 'n',
                    keyPointCloudSprayCuboid: 'y'
                },
                gridViewRendering: 'cover',
                gridViewThumbnailQuality: 'high',
                imageInterpolation: false,
                showAnnotationTextLabels: true,
                showBoundingBoxesForSegmentation: false,
                enforceColoringByClass: true,
                showAnnotationCard: false
            })
        ).toEqual({
            key_hide_annotations: 'h',
            key_toggle_edit_mode: 't',
            grid_view_sample_rendering: 'cover',
            grid_view_thumbnail_quality: 'high',
            image_interpolation: false,
            show_annotation_text_labels: true,
            show_bounding_boxes_for_segmentation: false,
            enforce_coloring_by_class: true,
            show_annotation_card: false,
            key_toolbar_selection: 'a',
            key_toolbar_drag: 'g',
            key_toolbar_bounding_box: 'q',
            key_toolbar_segmentation_mask: 'w',
            key_toolbar_slic: 'f',
            key_toolbar_polygon: 'k',
            key_toolbar_brush: 'p',
            key_toolbar_eraser: 'o',
            key_previous_camera: ',',
            key_next_camera: '.',
            key_point_cloud_select: 'z',
            key_point_cloud_create_cuboid: 'n',
            key_point_cloud_spray_cuboid: 'y'
        });
    });
});

describe('normalizeShortcutKey', () => {
    it('normalizes space to the Space key name', () => {
        expect(normalizeShortcutKey(createKeyboardEvent(' '))).toBe('Space');
    });

    it('normalizes lowercase letters as lowercase', () => {
        expect(normalizeShortcutKey(createKeyboardEvent('a'))).toBe('a');
    });

    it('keeps uppercase letters when caps lock is active', () => {
        expect(normalizeShortcutKey(createKeyboardEvent('A', true))).toBe('A');
    });

    it('keeps non-letter keys unchanged', () => {
        expect(normalizeShortcutKey(createKeyboardEvent('Escape'))).toBe('Escape');
    });
});

describe('SettingsDialogState', () => {
    it('hydrates form state from settings', () => {
        const state = new SettingsDialogState();
        const customSettings: SettingView = {
            ...TEST_SETTINGS,
            key_hide_annotations: 'h',
            image_interpolation: false,
            grid_view_sample_rendering: 'cover',
            show_annotation_text_labels: true,
            enforce_coloring_by_class: true,
            show_annotation_card: false
        };

        state.hydrate(customSettings);

        expect(state.shortcuts.hideAnnotations).toBe('h');
        expect(state.imageInterpolation).toBe(false);
        expect(state.gridViewRendering).toBe('cover');
        expect(state.showAnnotationTextLabels).toBe(true);
        expect(state.enforceColoringByClass).toBe(true);
        expect(state.showAnnotationCard).toBe(false);
    });

    it('clears recording state on clearRecording', () => {
        const state = new SettingsDialogState();
        state.startRecording('hideAnnotations');

        expect(state.recordingShortcut).toBe('hideAnnotations');

        state.clearRecording();

        expect(state.recordingShortcut).toBeNull();
    });

    it('records a shortcut and updates only the targeted key', () => {
        const state = new SettingsDialogState();
        state.hydrate(TEST_SETTINGS);
        state.startRecording('toggleEditMode');

        const event = new KeyboardEvent('keydown', { key: 'g' });
        state.handleKeyDown(event);

        expect(state.shortcuts.toggleEditMode).toBe('g');
        // Other shortcuts remain unchanged
        expect(state.shortcuts.hideAnnotations).toBe('v');
        expect(state.shortcuts.keyToolbarSelection).toBe('s');
        expect(state.recordingShortcut).toBeNull();
    });

    it('cancels recording on Escape', () => {
        const state = new SettingsDialogState();
        state.hydrate(TEST_SETTINGS);
        state.startRecording('hideAnnotations');

        const event = new KeyboardEvent('keydown', { key: 'Escape', cancelable: true });
        state.handleKeyDown(event);

        expect(state.shortcuts.hideAnnotations).toBe('v');
        expect(state.recordingShortcut).toBeNull();
        expect(event.defaultPrevented).toBe(true);
    });

    it('records the next camera shortcut and saves it', () => {
        const state = new SettingsDialogState();
        state.hydrate(TEST_SETTINGS);
        state.startRecording('keyNextCamera');

        state.handleKeyDown(new KeyboardEvent('keydown', { key: '.' }));

        expect(state.shortcuts.keyNextCamera).toBe('.');
        expect(state.shortcuts.keyPreviousCamera).toBe('[');
        expect(state.getSavePayload().key_next_camera).toBe('.');
    });

    it('keeps recording past modifier keys and records the typed character', () => {
        const state = new SettingsDialogState();
        state.hydrate(TEST_SETTINGS);
        state.startRecording('keyNextCamera');

        state.handleKeyDown(new KeyboardEvent('keydown', { key: 'AltGraph' }));
        expect(state.recordingShortcut).toBe('keyNextCamera');
        state.handleKeyDown(new KeyboardEvent('keydown', { key: 'Shift' }));
        expect(state.recordingShortcut).toBe('keyNextCamera');

        state.handleKeyDown(
            new KeyboardEvent('keydown', { key: ']', altKey: true, ctrlKey: true })
        );

        expect(state.shortcuts.keyNextCamera).toBe(']');
        expect(state.recordingShortcut).toBeNull();
    });

    it('does not record Space as a camera shortcut', () => {
        const state = new SettingsDialogState();
        state.hydrate(TEST_SETTINGS);
        state.startRecording('keyPreviousCamera');

        state.handleKeyDown(new KeyboardEvent('keydown', { key: ' ' }));

        expect(state.shortcuts.keyPreviousCamera).toBe('[');
        expect(state.recordingShortcut).toBe('keyPreviousCamera');
    });

    it.each(['W', 'd', 'e', '3', 'ArrowLeft', 'Enter', 'Delete'])(
        'does not record the reserved workspace key %s as a point cloud shortcut',
        (key) => {
            const state = new SettingsDialogState();
            state.hydrate(TEST_SETTINGS);
            state.startRecording('keyPointCloudSelect');

            state.handleKeyDown(new KeyboardEvent('keydown', { key }));

            expect(state.shortcuts.keyPointCloudSelect).toBe('q');
            expect(state.recordingShortcut).toBe('keyPointCloudSelect');
        }
    );

    it.each([
        ['keyPointCloudCreateCuboid', 'q'],
        ['keyPointCloudSelect', ']'],
        ['keyNextCamera', 'C']
    ] as const)(
        'does not record %s on the key of another point cloud shortcut (%s)',
        (shortcut, key) => {
            const state = new SettingsDialogState();
            state.hydrate(TEST_SETTINGS);
            const before = state.shortcuts[shortcut];
            state.startRecording(shortcut);

            state.handleKeyDown(new KeyboardEvent('keydown', { key }));

            expect(state.shortcuts[shortcut]).toBe(before);
            expect(state.recordingShortcut).toBe(shortcut);
        }
    );

    it('does not record edit mode on the spray brush size and remove keys', () => {
        const state = new SettingsDialogState();
        state.hydrate(TEST_SETTINGS);
        state.startRecording('toggleEditMode');

        state.handleKeyDown(new KeyboardEvent('keydown', { key: 'z' }));
        state.handleKeyDown(new KeyboardEvent('keydown', { key: 'x' }));
        state.handleKeyDown(new KeyboardEvent('keydown', { key: 'r' }));

        expect(state.recordingShortcut).toBe('toggleEditMode');
        expect(state.shortcuts.toggleEditMode).toBe('e');
    });

    it('does not record the edit mode key on a point cloud shortcut key', () => {
        const state = new SettingsDialogState();
        state.hydrate(TEST_SETTINGS);
        state.startRecording('toggleEditMode');

        state.handleKeyDown(new KeyboardEvent('keydown', { key: 'q' }));
        expect(state.recordingShortcut).toBe('toggleEditMode');
        state.handleKeyDown(new KeyboardEvent('keydown', { key: 'g' }));

        expect(state.shortcuts.toggleEditMode).toBe('g');
    });

    it('records a point cloud shortcut again on its own key', () => {
        const state = new SettingsDialogState();
        state.hydrate(TEST_SETTINGS);
        state.startRecording('keyPointCloudSelect');

        state.handleKeyDown(new KeyboardEvent('keydown', { key: 'q' }));

        expect(state.shortcuts.keyPointCloudSelect).toBe('q');
        expect(state.recordingShortcut).toBeNull();
    });

    it('records the point cloud tool shortcuts and saves them', () => {
        const state = new SettingsDialogState();
        state.hydrate(TEST_SETTINGS);

        state.startRecording('keyPointCloudSelect');
        state.handleKeyDown(new KeyboardEvent('keydown', { key: 'y' }));
        state.startRecording('keyPointCloudCreateCuboid');
        state.handleKeyDown(new KeyboardEvent('keydown', { key: 'n' }));

        expect(state.getSavePayload()).toMatchObject({
            key_point_cloud_select: 'y',
            key_point_cloud_create_cuboid: 'n'
        });
    });

    it.each(['z', 'x', 'c', 'q'])(
        'does not record the spray cuboid shortcut on the taken key %s',
        (key) => {
            const state = new SettingsDialogState();
            state.hydrate(TEST_SETTINGS);
            state.startRecording('keyPointCloudSprayCuboid');

            state.handleKeyDown(new KeyboardEvent('keydown', { key }));

            expect(state.shortcuts.keyPointCloudSprayCuboid).toBe('b');
            expect(state.recordingShortcut).toBe('keyPointCloudSprayCuboid');
        }
    );

    it('keeps R reserved for the spray remove key after the edit mode key moves', () => {
        const state = new SettingsDialogState();
        state.hydrate({ ...TEST_SETTINGS, key_toggle_edit_mode: 't' });
        state.startRecording('keyPointCloudSprayCuboid');

        state.handleKeyDown(new KeyboardEvent('keydown', { key: 'r' }));
        expect(state.recordingShortcut).toBe('keyPointCloudSprayCuboid');
        state.handleKeyDown(new KeyboardEvent('keydown', { key: 'y' }));

        expect(state.shortcuts.keyPointCloudSprayCuboid).toBe('y');
        expect(state.getSavePayload().key_point_cloud_spray_cuboid).toBe('y');
    });

    it('still records a workspace key as an image annotation shortcut', () => {
        const state = new SettingsDialogState();
        state.hydrate(TEST_SETTINGS);
        state.startRecording('keyToolbarSelection');

        state.handleKeyDown(new KeyboardEvent('keydown', { key: 'w' }));

        expect(state.shortcuts.keyToolbarSelection).toBe('w');
    });

    it('ignores keydown when not recording', () => {
        const state = new SettingsDialogState();
        state.hydrate(TEST_SETTINGS);

        const event = new KeyboardEvent('keydown', { key: 'q' });
        state.handleKeyDown(event);

        // Nothing should change
        expect(state.shortcuts.hideAnnotations).toBe('v');
        expect(state.shortcuts.toggleEditMode).toBe('e');
    });

    it('reports changes against the hydrated settings', () => {
        const state = new SettingsDialogState();
        state.hydrate(TEST_SETTINGS);
        expect(state.hasChanges).toBe(false);

        state.shortcuts.hideAnnotations = 'z';
        expect(state.hasChanges).toBe(true);

        state.shortcuts.hideAnnotations = 'v';
        expect(state.hasChanges).toBe(false);
    });

    it('getSavePayload includes both modified and unmodified fields', () => {
        const state = new SettingsDialogState();
        state.hydrate(TEST_SETTINGS);
        state.shortcuts.hideAnnotations = 'z';
        state.imageInterpolation = false;
        state.enforceColoringByClass = true;
        state.showAnnotationCard = false;

        const payload = state.getSavePayload();

        expect(payload).toEqual(
            expect.objectContaining({
                key_hide_annotations: 'z',
                image_interpolation: false,
                enforce_coloring_by_class: true,
                show_annotation_card: false,
                grid_view_sample_rendering: 'contain'
            })
        );
    });
});

function createKeyboardEvent(key: string, isCapsLockActive = false): ShortcutKeyboardEvent {
    return {
        key,
        getModifierState: (modifierKey: string) => modifierKey === 'CapsLock' && isCapsLockActive
    };
}
