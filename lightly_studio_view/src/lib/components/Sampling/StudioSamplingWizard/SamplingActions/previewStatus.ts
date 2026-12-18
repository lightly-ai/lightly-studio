export interface PreviewCountField {
    count: number | null | undefined;
    extending: boolean;
    isMaximum: boolean;
}

interface PreviewStatusParams {
    ids: string[];
    countField: PreviewCountField;
    quantity: string;
    selected: ReadonlySet<string> | undefined;
    visible: number | undefined;
}

function previewSize(
    field: Pick<PreviewCountField, 'extending' | 'isMaximum'>,
    previewCount: number,
    quantity: string
) {
    if (field.extending) return `${previewCount} ${quantity} in total`;
    if (field.isMaximum) return `${previewCount} ${quantity} remaining`;
}

export function previewStatus({
    ids,
    countField,
    quantity,
    selected,
    visible
}: PreviewStatusParams) {
    const count = ids.length;
    if (visible !== undefined && visible < count) {
        return {
            warning: `${visible} of ${count} previewed ${quantity} visible. All will be saved.`
        };
    }
    const size = previewSize(countField, count, quantity);
    const selectionMatches = selected?.size === count && ids.every((id) => selected.has(id));
    if (!selectionMatches) {
        if (size) return { warning: `Save will use the original preview (${size}).` };
        return { warning: `Save will use the original ${count} previewed ${quantity}.` };
    }
    if (visible === undefined)
        return { warning: `Save will use all ${count} previewed ${quantity}.` };
    if (size) return { summary: size };
    if (countField.count !== count) return { summary: `${count} ${quantity} in preview` };
    return { summary: 'Preview ready' };
}
