import { derived, readable, type Readable } from 'svelte/store';
import type {
    AnnotationsFilter,
    SampleFilter,
    ImageFilter,
    VideoFrameFilter,
    VideoFilter,
    OperatorContextRequest,
    OperatorScope,
    SampleType
} from '#lib/api/lightly_studio_local/index.ts';
import {
    isSampleDetailsRoute,
    isFrameDetailsRoute,
    isVideoDetailsRoute,
    isAnnotationDetailsRoute,
    isImagesRoute,
    isVideosRoute,
    isVideoFramesRoute,
    isAnnotationsRoute,
    isCaptionsRoute
} from '#lib/routes.ts';
import { useImageFilters } from '#lib/hooks/useImageFilters/useImageFilters.ts';
import { useVideoFilters } from '#lib/hooks/useVideoFilters/useVideoFilters.ts';
import { useFramesFilter } from '#lib/hooks/useFramesFilter/useFramesFilter.ts';
import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';

export type PageContext = {
    routeId: string | null;
    collectionId: string;
    sampleId: string | null;
    annotationId: string | null;
    sampleType: SampleType | null;
};

export type OperatorContextFilter = OperatorContextRequest['context_filter'];

export function resolveIsDetailPage(routeId: string | null): boolean {
    return (
        isSampleDetailsRoute(routeId) ||
        isFrameDetailsRoute(routeId) ||
        isVideoDetailsRoute(routeId) ||
        isAnnotationDetailsRoute(routeId)
    );
}

export function resolveScopeLabel(
    sampleType: SampleType | null,
    isOnDetailPage: boolean,
    scopeCount: number,
    hasActiveFilter: boolean
): string {
    if (sampleType === null) return 'the entire collection';
    if (isOnDetailPage) {
        return `the currently viewed ${sampleType.replaceAll('_', ' ')}`;
    }
    const typeName = sampleType.replaceAll('_', ' ');
    const plural = scopeCount === 1 ? typeName : `${typeName}s`;
    if (hasActiveFilter) {
        return `${scopeCount} filtered ${plural}`;
    }
    return `all ${scopeCount} ${plural}`;
}

export function resolveContextFilter(
    pageContext: PageContext,
    imageFilter: ImageFilter | null,
    videoFilter: VideoFilter | null,
    frameFilter: VideoFrameFilter | null,
    annotationFilterIds: Set<string>,
    tagsSelected: Set<string>
): OperatorContextFilter {
    const { routeId } = pageContext;
    const viewedSampleFilter = resolveViewedSampleFilter(pageContext);
    if (viewedSampleFilter) return viewedSampleFilter;
    if (isAnnotationsRoute(routeId)) {
        return resolveAnnotationsFilter(annotationFilterIds, tagsSelected);
    }
    if (isCaptionsRoute(routeId))
        return { filter_type: 'sample', has_captions: true } satisfies SampleFilter;
    return resolveGridFilter(routeId, imageFilter, videoFilter, frameFilter);
}

// True only when the user has applied explicit filters — excludes intrinsic route constraints
// (e.g. the captions route always sends has_captions:true, which is not a user-applied filter).
export function resolveHasActiveFilter(
    routeId: string | null,
    hasGridFilters: boolean,
    annotationFilterIds: Set<string>,
    tagsSelected: Set<string>
): boolean {
    if (isAnnotationsRoute(routeId)) {
        return annotationFilterIds.size > 0 || tagsSelected.size > 0;
    }
    if (isImagesRoute(routeId) || isVideosRoute(routeId) || isVideoFramesRoute(routeId)) {
        return hasGridFilters;
    }
    return false;
}

export function useOperatorContext(
    pageContext: Readable<PageContext>,
    tagsSelected: Readable<Set<string>> = readable(new Set<string>()),
    hasGridFilters: Readable<boolean> = readable(false)
) {
    const routeId = derived(pageContext, ($p) => $p.routeId);

    const isOnDetailPage = derived(routeId, resolveIsDetailPage);
    const currentScope = derived(pageContext, ($p) => $p.sampleType as OperatorScope | null);

    const { imageFilter } = useImageFilters();
    const { videoFilter } = useVideoFilters();
    const { frameFilter } = useFramesFilter();
    const { selectedAnnotationFilterIds, filteredSampleCount, filteredAnnotationCount } =
        useGlobalStorage();

    const contextFilter = derived(
        [
            pageContext,
            imageFilter,
            videoFilter,
            frameFilter,
            selectedAnnotationFilterIds,
            tagsSelected
        ],
        ([
            $p,
            $imageFilter,
            $videoFilter,
            $frameFilter,
            $annotationFilterIds,
            $tagsSelected
        ]): OperatorContextFilter =>
            resolveContextFilter(
                $p,
                $imageFilter,
                $videoFilter,
                $frameFilter,
                $annotationFilterIds,
                $tagsSelected
            )
    );

    const hasActiveFilter = derived(
        [routeId, hasGridFilters, selectedAnnotationFilterIds, tagsSelected],
        ([$routeId, $hasGridFilters, $annotationFilterIds, $tagsSelected]) =>
            resolveHasActiveFilter($routeId, $hasGridFilters, $annotationFilterIds, $tagsSelected)
    );

    const scopeCount = derived(
        [routeId, filteredSampleCount, filteredAnnotationCount],
        ([$routeId, $sampleCount, $annotationCount]) =>
            isAnnotationsRoute($routeId) ? $annotationCount : $sampleCount
    );

    const scopeLabel = derived(
        [pageContext, isOnDetailPage, scopeCount, hasActiveFilter],
        ([$p, $isDetail, $count, $hasFilter]) =>
            resolveScopeLabel($p.sampleType, $isDetail, $count, $hasFilter)
    );

    return {
        currentScope,
        scopeLabel,
        isOnDetailPage,
        contextFilter
    };
}

function resolveViewedSampleFilter({
    routeId,
    sampleId,
    annotationId
}: Pick<PageContext, 'routeId' | 'sampleId' | 'annotationId'>): OperatorContextFilter {
    const isViewingAnnotation = isAnnotationDetailsRoute(routeId) && annotationId;
    const viewedId = isViewingAnnotation ? annotationId : sampleId;
    if (!resolveIsDetailPage(routeId) || !viewedId) return undefined;
    return { filter_type: 'sample', sample_ids: [viewedId] } satisfies SampleFilter;
}

function resolveAnnotationsFilter(
    annotationFilterIds: Set<string>,
    tagsSelected: Set<string>
): OperatorContextFilter {
    const labelIds = Array.from(annotationFilterIds);
    const tagIds = Array.from(tagsSelected);
    if (labelIds.length === 0 && tagIds.length === 0) return undefined;
    return {
        filter_type: 'annotations',
        ...(labelIds.length > 0 && { annotation_label_ids: labelIds }),
        ...(tagIds.length > 0 && { tag_ids: tagIds })
    } satisfies AnnotationsFilter;
}

function resolveGridFilter(
    routeId: string | null,
    imageFilter: ImageFilter | null,
    videoFilter: VideoFilter | null,
    frameFilter: VideoFrameFilter | null
): OperatorContextFilter {
    if (isImagesRoute(routeId))
        return imageFilter ? { ...imageFilter, filter_type: 'image' } : undefined;
    if (isVideosRoute(routeId))
        return videoFilter ? { ...videoFilter, filter_type: 'video' } : undefined;
    if (isVideoFramesRoute(routeId))
        return frameFilter ? { ...frameFilter, filter_type: 'video_frame' } : undefined;
    return undefined;
}
