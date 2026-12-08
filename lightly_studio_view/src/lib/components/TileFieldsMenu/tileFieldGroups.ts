import { TILE_FIELD_CLASSIFICATIONS, type TileFieldId } from '$lib/utils';

/** The images grid shows the classifications until the user picks fields, as tiles did before. */
export const IMAGE_TILE_FIELD_GRID: { defaultFieldIds: TileFieldId[] } = {
    defaultFieldIds: [TILE_FIELD_CLASSIFICATIONS]
};
