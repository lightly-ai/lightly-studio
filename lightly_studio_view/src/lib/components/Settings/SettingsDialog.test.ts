import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { writable } from 'svelte/store';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import SettingsDialog from './SettingsDialog.svelte';
import { useSettingsDialog } from '#lib/hooks/useSettingsDialog/useSettingsDialog.ts';

// Mock the useSettings hook
vi.mock('#lib/hooks/useSettings.ts', () => {
    const mockSaveSettings = vi.fn().mockResolvedValue({ success: true });

    const settingsStore = writable({
        key_hide_annotations: 'v',
        key_go_back: 'Escape',
        key_toggle_edit_mode: 'e',
        grid_view_sample_rendering: 'contain',
        grid_view_thumbnail_quality: 'raw',
        image_interpolation: true,
        show_annotation_text_labels: false,
        show_sample_filenames: true,
        show_bounding_boxes_for_segmentation: true,
        enforce_coloring_by_class: false,
        show_annotation_card: true,
        key_toolbar_selection: 's',
        key_toolbar_drag: 'd',
        key_toolbar_bounding_box: 'b',
        key_toolbar_segmentation_mask: 'm',
        key_toolbar_slic: 'a',
        key_toolbar_polygon: 'p',
        key_toolbar_brush: 'r',
        key_toolbar_eraser: 'x',
        key_previous_camera: '[',
        key_next_camera: ']',
        key_point_cloud_select: 'q',
        key_point_cloud_create_cuboid: 'c',
        key_point_cloud_spray_cuboid: 'b'
    });
    const isLoadedStore = writable(true);

    return {
        useSettings: () => ({
            settingsStore,
            isLoadedStore,
            saveSettings: mockSaveSettings
        })
    };
});

// The annotation classes tab needs a query client, which these tests do not provide.
vi.mock('./AnnotationClassesTab/useAnnotationClasses', () => ({
    useAnnotationClasses: () => ({
        query: { data: [], isLoading: false },
        addClass: async () => ({}),
        renameClass: async () => {},
        deleteClass: async () => {}
    })
}));

vi.mock('./AnnotationSourcesTab/useAnnotationSources', () => ({
    useAnnotationSources: () => ({
        query: { data: [], isLoading: false }
    })
}));

// Get reference to the mocked function
import { useSettings } from '#lib/hooks/useSettings.ts';

vi.mock('#lib/hooks/useSaveAnnotationClassColor/useSaveAnnotationClassColor.svelte.ts', () => ({
    useSaveAnnotationClassColor: () => ({ saveClassColor: vi.fn().mockResolvedValue(undefined) })
}));
const { openSettingsDialog, closeSettingsDialog } = useSettingsDialog();

async function openDialog() {
    openSettingsDialog();
    await waitFor(() =>
        expect(screen.getByText('Configure your application preferences.')).toBeInTheDocument()
    );
}

async function openTab(name: string) {
    await fireEvent.click(screen.getByRole('tab', { name }));
}

describe('SettingsDialog', () => {
    beforeEach(() => {
        vi.resetAllMocks();
        const { saveSettings } = useSettings();
        saveSettings.mockResolvedValue({ success: true });
        closeSettingsDialog();
    });

    afterEach(() => {
        document.body.innerHTML = '';
        closeSettingsDialog();
    });

    it('should be closed by default', () => {
        render(SettingsDialog);
        expect(
            screen.queryByText('Configure your application preferences.')
        ).not.toBeInTheDocument();
    });

    it('should open the dialog when requested through useSettingsDialog', async () => {
        render(SettingsDialog);
        expect(
            screen.queryByText('Configure your application preferences.')
        ).not.toBeInTheDocument();

        await openDialog();

        expect(screen.getByText('Configure your application preferences.')).toBeInTheDocument();
    });

    it('should record and save a keyboard shortcut', async () => {
        render(SettingsDialog);
        await openDialog();

        // Use getByLabelText to find the shortcut button via its <Label for="hide-annotations">
        const shortcutButton = screen.getByLabelText('Hide annotations');
        await fireEvent.click(shortcutButton);

        expect(screen.getByText('Press a key...')).toBeInTheDocument();

        await fireEvent.keyDown(document, { key: 'z' });
        expect(shortcutButton).toHaveTextContent('z');

        await fireEvent.click(screen.getByText('Save changes'));

        const { saveSettings } = useSettings();
        expect(saveSettings).toHaveBeenCalledWith(
            expect.objectContaining({
                key_hide_annotations: 'z'
            })
        );
    });

    it('should not pass key presses to app shortcuts while open', async () => {
        const appShortcutHandler = vi.fn();
        window.addEventListener('keydown', appShortcutHandler);
        render(SettingsDialog);
        await openDialog();

        await fireEvent.keyDown(screen.getByRole('dialog'), { key: 'e' });

        expect(appShortcutHandler).not.toHaveBeenCalled();
        window.removeEventListener('keydown', appShortcutHandler);
    });

    it('should close on Escape', async () => {
        render(SettingsDialog);
        await openDialog();

        await fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Escape' });

        await waitFor(() =>
            expect(
                screen.queryByText('Configure your application preferences.')
            ).not.toBeInTheDocument()
        );
    });

    it('should show Go back as a fixed Escape shortcut', async () => {
        render(SettingsDialog);
        await openDialog();

        const goBack = screen.getByLabelText('Go back');
        expect(goBack).toHaveTextContent('Escape');
        expect(goBack).toBeDisabled();
    });

    it('should show the polygon tool shortcut', async () => {
        render(SettingsDialog);
        await openDialog();

        expect(screen.getByLabelText('Polygon tool')).toHaveTextContent('p');
    });

    it('should cancel recording on Escape and keep the dialog open', async () => {
        const appShortcutHandler = vi.fn();
        window.addEventListener('keydown', appShortcutHandler);
        render(SettingsDialog);
        await openDialog();

        const shortcutButton = screen.getByLabelText('Hide annotations');
        await fireEvent.click(shortcutButton);
        await fireEvent.keyDown(document, { key: 'Escape' });

        expect(screen.queryByText('Press a key...')).not.toBeInTheDocument();
        expect(shortcutButton).toHaveTextContent('v');
        expect(screen.getByText('Settings')).toBeInTheDocument();
        expect(appShortcutHandler).not.toHaveBeenCalled();
        window.removeEventListener('keydown', appShortcutHandler);
    });

    it('should open on the Shortcuts tab', async () => {
        render(SettingsDialog);
        await openDialog();
        await openTab('Annotations');
        await fireEvent.click(screen.getByText('Cancel'));
        await openDialog();

        expect(screen.getByRole('tab', { name: 'Shortcuts' })).toHaveAttribute(
            'aria-selected',
            'true'
        );
        expect(screen.queryByRole('switch')).not.toBeInTheDocument();
    });

    it('should keep unsaved changes across tabs and stop recording on tab switch', async () => {
        render(SettingsDialog);
        await openDialog();

        await fireEvent.click(screen.getByLabelText('Hide annotations'));
        await openTab('Annotations');
        await fireEvent.click(screen.getByRole('switch', { name: 'Always color by class' }));
        await fireEvent.keyDown(document, { key: 'z' });
        await openTab('Shortcuts');

        expect(screen.queryByText('Press a key...')).not.toBeInTheDocument();

        await fireEvent.click(screen.getByText('Save changes'));

        const { saveSettings } = useSettings();
        expect(saveSettings).toHaveBeenCalledWith(
            expect.objectContaining({ key_hide_annotations: 'v', enforce_coloring_by_class: true })
        );
    });

    it('should toggle a switch and save the updated value', async () => {
        render(SettingsDialog);
        await openDialog();
        await openTab('Annotations');

        const toggle = screen.getByRole('switch', { name: 'Show annotation class names' });
        expect(toggle).toHaveAttribute('aria-checked', 'false');

        await fireEvent.click(toggle);
        await fireEvent.click(screen.getByText('Save changes'));

        const { saveSettings } = useSettings();
        expect(saveSettings).toHaveBeenCalledWith(
            expect.objectContaining({
                show_annotation_text_labels: true
            })
        );
    });

    it('should show and save the enforce coloring by class switch', async () => {
        render(SettingsDialog);
        await openDialog();
        await openTab('Annotations');

        const toggle = screen.getByRole('switch', { name: 'Always color by class' });
        expect(toggle).toHaveAttribute('aria-checked', 'false');

        await fireEvent.click(toggle);
        await fireEvent.click(screen.getByText('Save changes'));

        const { saveSettings } = useSettings();
        expect(saveSettings).toHaveBeenCalledWith(
            expect.objectContaining({
                enforce_coloring_by_class: true
            })
        );
    });

    it('should show and save the switch for the editor next to the selected annotation', async () => {
        render(SettingsDialog);
        await openDialog();
        await openTab('Annotations');

        const toggle = screen.getByRole('switch', {
            name: 'Show editor next to selected annotation'
        });
        expect(toggle).toHaveAttribute('aria-checked', 'true');

        await fireEvent.click(toggle);
        await fireEvent.click(screen.getByText('Save changes'));

        const { saveSettings } = useSettings();
        expect(saveSettings).toHaveBeenCalledWith(
            expect.objectContaining({
                show_annotation_card: false
            })
        );
    });

    it('should disable image interpolation and save the setting', async () => {
        render(SettingsDialog);
        await openDialog();
        await openTab('Display');

        const toggle = screen.getByRole('switch', { name: 'Image interpolation' });
        expect(toggle).toHaveAttribute('aria-checked', 'true');

        await fireEvent.click(toggle);
        await fireEvent.click(screen.getByText('Save changes'));

        const { saveSettings } = useSettings();
        expect(saveSettings).toHaveBeenCalledWith(
            expect.objectContaining({ image_interpolation: false })
        );
    });

    it('should enable Save changes only while there are unsaved changes', async () => {
        render(SettingsDialog);
        await openDialog();
        await openTab('Display');

        const saveButton = screen.getByRole('button', { name: 'Save changes' });
        expect(saveButton).toBeDisabled();
        await fireEvent.mouseEnter(saveButton.parentElement!);
        expect(screen.getByText('No changes to save')).toBeInTheDocument();

        const toggle = screen.getByRole('switch', { name: 'Image interpolation' });
        await fireEvent.click(toggle);
        expect(saveButton).toBeEnabled();

        await fireEvent.click(toggle);
        expect(saveButton).toBeDisabled();
    });

    it('should save a Display change after visiting the Annotation classes tab', async () => {
        render(SettingsDialog);
        await openDialog();
        await openTab('Display');
        await fireEvent.click(screen.getByRole('switch', { name: 'Image interpolation' }));
        await openTab('Annotation classes');

        await fireEvent.click(screen.getByText('Save changes'));

        const { saveSettings } = useSettings();
        expect(saveSettings).toHaveBeenCalledWith(
            expect.objectContaining({ image_interpolation: false })
        );
    });

    it('says that annotation source changes save immediately', async () => {
        render(SettingsDialog);
        await openDialog();

        await openTab('Annotation sources');

        expect(
            screen.getByText('Changes to annotation sources save immediately.')
        ).toBeInTheDocument();
    });

    it('should show saving state while submitting', async () => {
        const { saveSettings } = useSettings();
        let resolvePromise: () => void;
        saveSettings.mockImplementation(
            () =>
                new Promise((resolve) => {
                    resolvePromise = () => resolve({ success: true });
                })
        );

        render(SettingsDialog);
        await openDialog();
        await openTab('Display');
        await fireEvent.click(screen.getByRole('switch', { name: 'Image interpolation' }));

        await fireEvent.click(screen.getByText('Save changes'));
        expect(screen.getByText('Saving...')).toBeInTheDocument();

        resolvePromise!();

        await waitFor(() => {
            expect(
                screen.queryByText('Configure your application preferences.')
            ).not.toBeInTheDocument();
        });
    });

    it('should close without saving when cancel is clicked', async () => {
        render(SettingsDialog);
        await openDialog();

        // Make a change first
        const shortcutButton = screen.getByLabelText('Hide annotations');
        await fireEvent.click(shortcutButton);
        await fireEvent.keyDown(document, { key: 'z' });

        await fireEvent.click(screen.getByText('Cancel'));

        expect(
            screen.queryByText('Configure your application preferences.')
        ).not.toBeInTheDocument();

        const { saveSettings } = useSettings();
        expect(saveSettings).not.toHaveBeenCalled();
    });

    it('should show the point cloud shortcuts', async () => {
        render(SettingsDialog);
        await openDialog();

        expect(screen.getByText('Image annotation')).toBeInTheDocument();
        expect(screen.getByText('Point cloud')).toBeInTheDocument();
        expect(screen.getByLabelText('Select cuboid')).toHaveTextContent('q');
        expect(screen.getByLabelText('Create cuboid')).toHaveTextContent('c');
        const moveCamera = screen.getByLabelText('Move camera');
        expect(moveCamera).toHaveTextContent('W / A / S / D');
        expect(moveCamera).toBeDisabled();
        expect(screen.getByLabelText('Delete selected cuboid')).toHaveTextContent(
            'Delete / Backspace'
        );
        expect(screen.getByLabelText('Previous camera')).toHaveTextContent('[');
        expect(screen.getByLabelText('Next camera')).toHaveTextContent(']');
        const open = screen.getByLabelText('Open camera 1–9');
        expect(open).toHaveTextContent('1–9');
        expect(open).toBeDisabled();
    });

    it('should have unique IDs for all shortcut controls', async () => {
        render(SettingsDialog);
        await openDialog();

        const ids = [
            'hide-annotations',
            'go-back',
            'toggle-edit-mode',
            'toolbar-selection',
            'toolbar-drag',
            'toolbar-bounding-box',
            'toolbar-segmentation-mask',
            'toolbar-brush-mode',
            'toolbar-eraser-mode',
            'change-brush-size',
            'previous-camera',
            'next-camera',
            'open-camera-n',
            'point-cloud-select',
            'point-cloud-create-cuboid',
            'play-pause',
            'previous-next-tick',
            'move-camera',
            'delete-cuboid',
            'move-cuboid',
            'cancel-deselect',
            'confirm-geometry',
            'zoom-timeline'
        ];

        for (const id of ids) {
            const elements = document.querySelectorAll(`#${id}`);
            expect(elements.length, `Expected exactly one element with id="${id}"`).toBe(1);
        }
    });
});
