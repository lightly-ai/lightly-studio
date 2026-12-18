import type { SuperpixelMaskEditor } from '@lightly-ai/slic';
import type { PixelMask } from '$lib/services/maskEditStore';

interface SlicStrokeProps {
    getEditor: () => SuperpixelMaskEditor | null;
    onActiveChange: (active: boolean) => void;
}

interface SlicStrokeResult {
    pixels: PixelMask;
    mode: 'add' | 'remove';
}

export function createSlicStroke({ getEditor, onActiveChange }: SlicStrokeProps) {
    let activeEditor: SuperpixelMaskEditor | null = null;
    let mode: SlicStrokeResult['mode'] = 'add';
    const finish = () => {
        activeEditor = null;
        onActiveChange(false);
    };
    return {
        begin(point: { x: number; y: number }, blocked = false) {
            if (blocked || activeEditor) return null;
            const editor = getEditor();
            if (!editor) return null;
            const preview = editor.beginStroke(point);
            mode = preview.mode === 'erase' ? 'remove' : 'add';
            activeEditor = editor;
            onActiveChange(true);
            return preview;
        },
        extend(point: { x: number; y: number }) {
            return activeEditor?.extendStroke(point) ?? null;
        },
        commit(): SlicStrokeResult | null {
            if (!activeEditor) return null;
            const pixels = activeEditor.commitStroke();
            finish();
            return pixels && { pixels, mode };
        },
        cancel() {
            activeEditor?.cancelStroke();
            finish();
        }
    };
}
