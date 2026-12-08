import type { Annotation } from './services/types';

export const GRID_PAGE_SIZE = 32;

export const ANNOTATION_TYPES: Record<Annotation['annotation_type'], string> = {
    object_detection: 'Object Detection',
    segmentation_mask: 'Segmentation Mask',
    classification: 'Classification',
    cuboid_3d: 'Cuboid 3D',
    polygon: 'Polygon',
    lines_3d: 'Lines 3D'
} as const;

export const AUTHENTICATION_SESSION_STORAGE_KEY = 'lightlyEnterprise';

export const IMAGE_ADJUSTMENT_DEFAULTS = {
    brightness: 1,
    contrast: 1,
    maskOpacity: 0.6
} as const;
