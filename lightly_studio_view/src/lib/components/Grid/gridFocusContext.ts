import { getContext, setContext } from 'svelte';

const KEY = Symbol('grid-focus');

/** Lets a grid control the Tab order and the keyboard focus of its tiles. */
export interface GridFocusContext {
    /** Returns true if the tile is the one Tab stop of the grid. */
    isTabStop: (index: number) => boolean;
    /** Returns true if the grid asks the tile to take the focus. */
    isFocusRequested: (index: number) => boolean;
    /** Tells the grid that the requested tile has the focus. */
    clearFocusRequest: () => void;
}

const OUTSIDE_GRID_CONTEXT: GridFocusContext = {
    isTabStop: () => true,
    isFocusRequested: () => false,
    clearFocusRequest: () => undefined
};

export const setGridFocusContext = (context: GridFocusContext): void => {
    setContext(KEY, context);
};

/** Returns the focus context of the parent grid. Outside a grid, each tile is a Tab stop. */
export const getGridFocusContext = (): GridFocusContext =>
    getContext<GridFocusContext | undefined>(KEY) ?? OUTSIDE_GRID_CONTEXT;
