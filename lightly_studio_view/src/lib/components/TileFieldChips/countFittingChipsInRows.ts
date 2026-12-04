interface CountFittingChipsInRowsParams {
    chipWidths: number[];
    /** The width of one row. */
    available: number;
    /** The room for the +N chip, the gap before it included. */
    moreWidth: number;
    gap: number;
    rows: number;
}

// Lays chips out left to right, wrapping like flex-wrap. Returns how many rows they take and the
// width used in the last row.
const layOut = (chipWidths: number[], available: number, gap: number) => {
    let rows = 1;
    let used = 0;
    for (const chipWidth of chipWidths) {
        const width = Math.min(chipWidth, available);
        if (used > 0 && used + gap + width > available) {
            rows++;
            used = width;
        } else {
            used = used === 0 ? width : used + gap + width;
        }
    }
    return { rows, lastRowUsed: used };
};

/**
 * Counts the chips that fit in `rows` wrapped rows. When some do not fit, it keeps room for the
 * +N chip at the end of the last row. It keeps at least the first chip.
 */
export const countFittingChipsInRows = ({
    chipWidths,
    available,
    moreWidth,
    gap,
    rows
}: CountFittingChipsInRowsParams): number => {
    if (layOut(chipWidths, available, gap).rows <= rows) return chipWidths.length;
    let count = chipWidths.length - 1;
    while (count > 1) {
        const layout = layOut(chipWidths.slice(0, count), available, gap);
        if (layout.rows <= rows && layout.lastRowUsed + moreWidth <= available) break;
        count--;
    }
    return count;
};
