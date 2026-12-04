const ROW_SELECTOR = '[data-roving-row]';
const CONTROL_SELECTOR = 'button, input, select, textarea, a[href], [tabindex]';
const HIDDEN_SELECTOR = '[aria-hidden="true"], [hidden]';

type ControlGrid = HTMLElement[][];

/**
 * Makes all rows of the container one Tab stop. Mark each row with `data-roving-row`.
 *
 * The arrow keys move the focus: up and down to the same control of the next row, left and right
 * to the next control in the row. Home and End go to the first and the last row. Without it, a
 * long list such as the annotation classes puts hundreds of Tab stops before the grid.
 */
export const rovingFocus = (container: HTMLElement) => {
    // The Tab stop stays on the first row until the user focuses another row.
    let lastFocusedControl: HTMLElement | null = null;

    const setTabStop = () => {
        const controls = getControlGrid(container).flat();
        const tabStop =
            lastFocusedControl && controls.includes(lastFocusedControl)
                ? lastFocusedControl
                : controls[0];
        for (const control of controls) {
            control.tabIndex = control === tabStop ? 0 : -1;
        }
    };

    const handleFocusIn = (event: FocusEvent) => {
        const isRowControl = getControlGrid(container).some((row) =>
            row.includes(event.target as HTMLElement)
        );
        if (!isRowControl) return;
        lastFocusedControl = event.target as HTMLElement;
        setTabStop();
    };

    const handleKeyDown = (event: KeyboardEvent) => {
        const grid = getControlGrid(container);
        const rowIndex = grid.findIndex((row) => row.includes(event.target as HTMLElement));
        if (rowIndex === -1) return;
        const columnIndex = grid[rowIndex].indexOf(event.target as HTMLElement);
        const nextControl = findNextControl(grid, rowIndex, columnIndex, event.key);
        if (!nextControl) return;
        event.preventDefault();
        nextControl.focus();
    };

    // Rows come and go with search and paging, and a row can swap its controls.
    const observer = new MutationObserver(setTabStop);
    observer.observe(container, { childList: true, subtree: true });
    container.addEventListener('focusin', handleFocusIn);
    container.addEventListener('keydown', handleKeyDown);
    setTabStop();

    return {
        destroy() {
            observer.disconnect();
            container.removeEventListener('focusin', handleFocusIn);
            container.removeEventListener('keydown', handleKeyDown);
        }
    };
};

const getControlGrid = (container: HTMLElement): ControlGrid =>
    Array.from(container.querySelectorAll<HTMLElement>(ROW_SELECTOR))
        .map((row) => Array.from(row.querySelectorAll<HTMLElement>(CONTROL_SELECTOR)))
        .map((controls) => controls.filter(isFocusable))
        .filter((controls) => controls.length > 0);

const isFocusable = (control: HTMLElement) =>
    !control.matches(':disabled') && !control.closest(HIDDEN_SELECTOR);

const findNextControl = (
    grid: ControlGrid,
    rowIndex: number,
    columnIndex: number,
    key: string
): HTMLElement | undefined => {
    switch (key) {
        case 'ArrowDown':
            return getClosestInRow(grid[rowIndex + 1], columnIndex);
        case 'ArrowUp':
            return getClosestInRow(grid[rowIndex - 1], columnIndex);
        case 'ArrowRight':
            return grid[rowIndex][columnIndex + 1];
        case 'ArrowLeft':
            return grid[rowIndex][columnIndex - 1];
        case 'Home':
            return getClosestInRow(grid[0], columnIndex);
        case 'End':
            return getClosestInRow(grid.at(-1), columnIndex);
        default:
            return undefined;
    }
};

// A row can have fewer controls, for example "No annotations" has no color or visibility button.
const getClosestInRow = (row: HTMLElement[] | undefined, columnIndex: number) =>
    row?.[Math.min(columnIndex, row.length - 1)];
