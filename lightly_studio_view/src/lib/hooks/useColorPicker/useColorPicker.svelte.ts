import { useCustomLabelColors } from '#lib/hooks/useCustomLabelColors.ts';
import { useCustomSourceColors } from '#lib/hooks/useCustomSourceColors/index.ts';
import { getColorByLabel, getColorBySource, hexToRgba, rgbaToHex } from '#lib/utils/index.ts';
import { onDestroy, untrack } from 'svelte';
import { fromStore } from 'svelte/store';

type SessionColor = NonNullable<
    Parameters<ReturnType<typeof useCustomLabelColors>['setPreviewColor']>[1]
>;

interface ClassColorPickerOptions {
    onCommit?: (color: SessionColor) => Promise<void>;
}

type ColorStore = Pick<
    ReturnType<typeof useCustomLabelColors>,
    | 'customColorsStore'
    | 'beginSave'
    | 'setSavedColor'
    | 'getGeneration'
    | 'setPreviewColor'
    | 'clearPreviewColor'
>;

/** A color picker for an annotation class. See `createColorPicker`. */
export const useClassColorPicker = (getName: () => string, options?: ClassColorPickerOptions) =>
    createColorPicker(getName, useCustomLabelColors(), getColorByLabel, options?.onCommit);

/** A color picker for an annotation source. See `createColorPicker`. */
export const useSourceColorPicker = (getName: () => string) =>
    createColorPicker(getName, useCustomSourceColors(), getColorBySource);

/**
 * Resolves the swatch colors for a name (with custom-color overrides applied),
 * plus the initial values to seed a color picker, and a setter to persist picks.
 *
 * `getName` is a function so the hook stays reactive when the consumer's name changes.
 */
function createColorPicker(
    getName: () => string,
    colorStore: ColorStore,
    getDefaultColor: typeof getColorByLabel,
    onCommit?: (color: SessionColor) => Promise<void>
) {
    const { beginSave, setSavedColor, getGeneration, setPreviewColor, clearPreviewColor } =
        colorStore;
    const colors = fromStore(colorStore.customColorsStore);
    // A session starts at the first setColor after a finished one. A rename can change the
    // name while the picker stays open, so the session follows the name.
    let session:
        | { owner: symbol; name: string; color: SessionColor; generation: number }
        | undefined;

    // Save a color through onCommit and show it meanwhile. The preview ends when the save
    // settles. A failed save leaves the saved color; the onCommit owner shows the toast.
    const commit = async (name: string, owner: symbol, color: SessionColor) => {
        const ticket = beginSave(name);
        try {
            await onCommit?.(color);
            setSavedColor(name, color, ticket);
        } catch {
            // Not rethrown: the onCommit owner reports the failure.
        } finally {
            clearPreviewColor(name, owner);
        }
    };

    $effect.pre(() => {
        const name = getName();
        untrack(() => {
            if (!session || session.name === name) return;
            clearPreviewColor(session.name, session.owner);
            session.name = name;
            setPreviewColor(name, session.color, session.owner);
        });
    });

    onDestroy(() => {
        if (session) clearPreviewColor(session.name, session.owner);
    });

    const customColor = $derived(colors.current[getName()]);
    const defaultBorder = $derived(getDefaultColor(getName(), 1).color);
    const defaultBackground = $derived(getDefaultColor(getName(), 0.35).color);

    const borderColor = $derived(customColor?.color ?? defaultBorder);
    const backgroundColor = $derived.by(() => {
        if (!customColor) return defaultBackground;
        return hexToRgba(customColor.color, customColor.alpha * 0.35);
    });

    const initialColor = $derived(customColor?.color ?? rgbaToHex(defaultBorder) ?? '#ff0000');
    const initialAlpha = $derived(customColor?.alpha ?? 1);

    return {
        get borderColor() {
            return borderColor;
        },
        get backgroundColor() {
            return backgroundColor;
        },
        get initialColor() {
            return initialColor;
        },
        get initialAlpha() {
            return initialAlpha;
        },
        setColor(color: string, alpha: number) {
            // A store reset (dataset switch) ends the session; later picks start a new one.
            if (session && session.generation !== getGeneration()) {
                clearPreviewColor(session.name, session.owner);
                session = undefined;
            }
            session ??= {
                owner: Symbol(),
                name: getName(),
                color: { color, alpha },
                generation: getGeneration()
            };
            session.color = { color, alpha };
            setPreviewColor(session.name, session.color, session.owner);
        },
        async finishColorChange(applied: boolean): Promise<void> {
            if (!session) return;

            const { owner, name, color, generation } = session;
            session = undefined;
            // The store was reset (dataset switch) while the picker was open.
            if (!applied || generation !== getGeneration()) {
                clearPreviewColor(name, owner);
                return;
            }
            await commit(name, owner, color);
        }
    };
}
