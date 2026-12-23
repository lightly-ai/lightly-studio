import {
    isAnnotationsRoute,
    isCaptionsRoute,
    isGroupsRoute,
    isImagesRoute,
    isMcapSequencesRoute,
    isVideoFramesRoute,
    isVideosRoute
} from '#lib/routes.ts';
import type { GridType } from '#lib/types.ts';

// The first matching route wins.
const GRID_TYPE_OF_ROUTE: [(routeId: string | null) => boolean, GridType][] = [
    [isAnnotationsRoute, 'annotations'],
    [isImagesRoute, 'images'],
    [isCaptionsRoute, 'captions'],
    [isVideoFramesRoute, 'video_frames'],
    [isVideosRoute, 'videos'],
    [isGroupsRoute, 'groups'],
    [isMcapSequencesRoute, 'mcap_sequences']
];

/** The grid type of a collection grid route, or `null` for a route that shows no grid. */
export const gridTypeOfRoute = (routeId: string | null): GridType | null =>
    GRID_TYPE_OF_ROUTE.find(([isRoute]) => isRoute(routeId))?.[1] ?? null;
