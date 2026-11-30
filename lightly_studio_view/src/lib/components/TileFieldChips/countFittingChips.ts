interface CountFittingChipsParams {
    chipWidths: number[];
    /** The width of the row. */
    available: number;
    /** The room for the +N chip, the gap before it included. */
    moreWidth: number;
    /** The gap between two chips. */
    gap: number;
}

const getRowWidth = (chipWidths: number[], gap: number): number =>
    chipWidths.reduce((total, width) => total + width, 0) +
    gap * Math.max(chipWidths.length - 1, 0);

/**
 * Counts the chips that fit in the row from the start. When some chips do not fit, it keeps room
 * for the +N chip. It keeps at least the first chip, which then truncates.
 */
export const countFittingChips = ({
    chipWidths,
    available,
    moreWidth,
    gap
}: CountFittingChipsParams): number => {
    if (getRowWidth(chipWidths, gap) <= available) return chipWidths.length;

    let count = 1;
    while (
        count < chipWidths.length &&
        getRowWidth(chipWidths.slice(0, count + 1), gap) + moreWidth <= available
    ) {
        count++;
    }
    return count;
};
