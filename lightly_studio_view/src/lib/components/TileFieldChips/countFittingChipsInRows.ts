interface CountFittingChipsInRowsParams {
    chipWidths: number[];
    rowWidth: number;
    moreChipWidth: number;
    gap: number;
    maxRows: number;
}

// Counts the rows that chips take when laid out left to right, wrapping like flex-wrap.
const countRows = (chipWidths: number[], rowWidth: number, gap: number): number => {
    let rows = 1;
    let used = 0;
    for (const chipWidth of chipWidths) {
        const width = Math.min(chipWidth, rowWidth);
        if (used > 0 && used + gap + width > rowWidth) {
            rows++;
            used = width;
        } else {
            used = used === 0 ? width : used + gap + width;
        }
    }
    return rows;
};

/**
 * Counts the chips that fit in `maxRows` wrapped rows. When some do not fit, it keeps room for the
 * +N chip after them. It keeps at least the first chip.
 */
export const countFittingChipsInRows = ({
    chipWidths,
    rowWidth,
    moreChipWidth,
    gap,
    maxRows
}: CountFittingChipsInRowsParams): number => {
    const fits = (widths: number[]) => countRows(widths, rowWidth, gap) <= maxRows;
    if (fits(chipWidths)) return chipWidths.length;
    let count = chipWidths.length - 1;
    while (count > 1 && !fits([...chipWidths.slice(0, count), moreChipWidth])) count--;
    return count;
};
