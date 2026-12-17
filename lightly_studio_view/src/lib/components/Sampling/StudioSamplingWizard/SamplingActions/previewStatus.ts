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
    const selectionMatches = selected?.size === count && ids.every((id) => selected.has(id));
    if (!selectionMatches || visible === undefined) {
        return `Save will use the original ${count} previewed ${quantity}.`;
    }
    if (countField.extending) return `${count} ${quantity} in total`;
    if (countField.isMaximum) return `${count} ${quantity} remaining`;
    if (countField.count !== count) return `${count} ${quantity} in preview`;
    return 'Preview ready';
}
