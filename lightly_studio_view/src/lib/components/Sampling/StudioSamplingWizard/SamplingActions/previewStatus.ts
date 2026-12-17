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

function previewSize(field: PreviewCountField, count: number, quantity: string) {
    if (field.extending) return `${count} ${quantity} in total`;
    if (field.isMaximum) return `${count} ${quantity} remaining`;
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
        return `${visible} of ${count} previewed ${quantity} visible. All will be saved.`;
    }
    const size = previewSize(countField, count, quantity);
    const selectionMatches = selected?.size === count && ids.every((id) => selected.has(id));
    if (!selectionMatches) {
        if (size) return `Save will use the original preview (${size}).`;
        return `Save will use the original ${count} previewed ${quantity}.`;
    }
    if (visible === undefined) return `Save will use all ${count} previewed ${quantity}.`;
    if (size) return size;
    if (countField.count !== count) return `${count} ${quantity} in preview`;
    return 'Preview ready';
}
