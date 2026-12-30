import type { CuboidBox } from '#lib/components/PointCloudLabelingWorkspace/CuboidDraft/index.ts';
import type { Snippet } from 'svelte';
import type {
    ColorMode,
    PointBatch,
    SceneViewState
} from '#lib/components/PointCloudViewer/index.ts';
import type {
    AnnotationClass,
    AnnotationSource,
    Bounds3,
    CuboidAnnotation,
    CuboidHandle,
    CameraMode,
    WorkspaceTool
} from '../domain';
import type { SourceStylesById } from '../useSourceStyles';
import type { createCuboidTransformState } from '../CuboidLayer/cuboidTransformState';
import type { CuboidLayerProps } from '../CuboidLayer/cuboidLayerProps';
import type { EgoRange } from '../EgoRange';
import type { SprayCuboid } from '#lib/components/PointCloudLabelingWorkspace/SprayCuboid/index.ts';
/** Rendering inputs and interaction callbacks for a reusable scene viewport. */
export interface SceneViewportProps {
    /** Optional header rendered inside the viewport focus boundary. */
    header?: Snippet;
    /** Optional editing controls anchored inside the viewport. */
    tools?: Snippet;
    /** Point positions and intensities consumed by the existing renderer. */
    batch?: PointBatch;
    /** Timeline tick on display. A change discards a cuboid draft. */
    tick?: number;
    /** Strategy used to color the point cloud. */
    colorMode?: ColorMode;
    /** Screen-space point size in CSS pixels. */
    pointSize?: number;
    /** Optional minimum and maximum intensity values used for coloring. */
    intensityRange?: [number, number];
    /** Cuboid annotations rendered over the point cloud (typically the transform overlay). */
    cuboids?: readonly CuboidAnnotation[];
    /** Annotation classes and colors used to render cuboids. */
    annotationClasses?: readonly AnnotationClass[];
    /** Available annotation sources for the active sequence. */
    annotationSources?: readonly AnnotationSource[];
    /** Line style and opacity of the annotation sources, by source ID. */
    sourceStyles?: SourceStylesById;
    /** Transform state shared with the parent; drives the gizmo and face-resize interactions. */
    transforms: ReturnType<typeof createCuboidTransformState>;
    /** World-space bounds for initial camera and ground placement. */
    pointCloudBounds?: Bounds3;
    /** Refits the camera whenever this changes, e.g. when the coordinate frame changes. */
    fitKey?: string;
    /** Identity of the currently selected cuboid, or null. */
    selectedAnnotationId?: string | null;
    /** Identity of the currently hovered cuboid, or null. */
    hoveredAnnotationId?: string | null;
    /** Tool that determines whether cuboids can be selected. */
    activeTool?: WorkspaceTool;
    /** Whether annotation editing is enabled. */
    isEditingMode?: boolean;
    /** Whether a cuboid is locked against edits. */
    isCuboidLocked?: (cuboid: CuboidAnnotation) => boolean;
    /** Projection orientation used for rendering and editing. */
    cameraMode?: CameraMode;
    /** Publishes the initial shared camera scale before other views synchronize. */
    isScaleSource?: boolean;
    /** Whether navigation buttons and shortcut hints are shown. */
    showNavigationHelpers?: boolean;
    /** Shows the subtle active-view border in multi-view layouts. */
    showActiveBorder?: boolean;
    /** Fires when the user selects or deselects a cuboid. */
    onselect?: (annotationId: string | null) => void;
    /** Fires when the pointer enters or leaves a cuboid. */
    onhover?: (annotationId: string | null, handle: CuboidHandle | null) => void;
    /** Creates an annotation from a drawn box. */
    onCreateCuboid?: (box: CuboidBox) => void;
    /** Region of a cuboid draft, drawn in any viewport; its points are highlighted. */
    draftCuboid?: CuboidBox | null;
    /** Reports the region whose points a cuboid draft takes in, or null without one. */
    onCuboidDraftChange?: (box: CuboidBox | null) => void;
    /** Spray state shared by every viewport; drives the spray brush. */
    spray?: SprayCuboid;
    /** Reports a completed annotation gizmo transform before it is committed. */
    onCuboidTransform?: CuboidLayerProps['onCuboidTransform'];
    /** Fires on the left arrow key. */
    onPreviousTick?: () => void;
    /** Fires on the right arrow key. */
    onNextTick?: () => void;
    /** Range around the ego; draws a ring and dims the points outside it. */
    egoRange?: EgoRange | null;
    /** Shared camera target and world-units-per-pixel scale. */
    viewState?: SceneViewState | null;
    /** Publishes camera navigation and scale changes to sibling views. */
    onViewStateChange?: (viewState: SceneViewState) => void;
}
