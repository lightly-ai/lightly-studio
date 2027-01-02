<script lang="ts">
    import { AnnotationType } from '#lib/api/lightly_studio_local/index.ts';
    import { useAnnotationLabelContext } from '#lib/contexts/SampleDetailsAnnotation.svelte.ts';
    import {
        isAssistedLabelingStatus,
        useSampleDetailsToolbarContext,
        type ToolbarStatus
    } from '#lib/contexts/SampleDetailsToolbar.svelte.ts';
    import LassoSelect from '@lucide/svelte/icons/lasso-select';
    import Search from '@lucide/svelte/icons/search';
    import { onMount, untrack } from 'svelte';
    import { isOverlayTarget } from '#lib/utils/index.ts';
    import { useSettings } from '#lib/hooks/useSettings.ts';
    import {
        Toolbar,
        type ToolbarItem,
        type ToolbarTrigger
    } from '#lib/components/ui/toolbar/index.ts';
    import MousePointer from '@lucide/svelte/icons/mouse-pointer';
    import Hand from '@lucide/svelte/icons/hand';
    import Brush from '@lucide/svelte/icons/brush';
    import Bot from '@lucide/svelte/icons/bot';
    import ScanEye from '@lucide/svelte/icons/scan-eye';
    import Pentagon from '@lucide/svelte/icons/pentagon';
    import { VectorSquareIcon } from '#lib/components/VectorSquareIcon/index.ts';
    import { useAssistedLabelingStatus } from '#lib/hooks/useAssistedLabelingStatus/index.ts';
    import { useLabelingModels } from '#lib/hooks/index.ts';
    import {
        getAllowedPolygonOutputs,
        getPolygonAnnotationType,
        getPolygonOutputOnActivate
    } from './polygonOutput';

    import { getSlicEngine } from '@lightly-ai/slic';

    let slicAvailable = $state(false);
    onMount(() => {
        let active = true;
        void getSlicEngine().then(
            () => {
                if (active) slicAvailable = true;
            },
            // Unsupported or blocked WASM keeps the toolbar entry hidden.
            (error) => console.error('AI-assisted labeling initialization failed', error)
        );
        return () => {
            active = false;
        };
    });

    const {
        collectionId,
        showSegmentationTool = true,
        isPending = false,
        selectedAnnotationType
    }: {
        collectionId: string;
        showSegmentationTool?: boolean;
        isPending?: boolean;
        /** The Polygon tool keeps a selected annotation of the type that it saves. */
        selectedAnnotationType?: string;
    } = $props();

    const { settingsStore } = useSettings();

    let isSpacePressed = false;

    const {
        context: annotationLabelContext,
        setAnnotationId,
        setAnnotationType,
        setLastCreatedAnnotationId,
        setIsDrawing,
        setIsErasing
    } = useAnnotationLabelContext();

    const {
        context: sampleDetailsToolbarContext,
        setBrushMode,
        setPolygonOutput,
        setStatus
    } = useSampleDetailsToolbarContext();

    const assistedLabelingStatus = useAssistedLabelingStatus();
    const isOnAssistedLabelingView = $derived(!annotationLabelContext.isOnAnnotationDetailsView);
    const labelingModels = useLabelingModels(() => ({
        collectionId,
        enabled: isOnAssistedLabelingView
    }));
    const showAssistedLabelingTools = $derived(
        isOnAssistedLabelingView && assistedLabelingStatus.disabledReason === null
    );
    const showLabelWithModelTool = $derived(isOnAssistedLabelingView && labelingModels.isAvailable);

    // The tools that create annotations stay off while the target source is unknown, so nothing
    // is drawn only to be refused. The annotation details view only edits and needs no target.
    const createToolDisabledReason = $derived(
        annotationLabelContext.isOnAnnotationDetailsView
            ? undefined
            : (annotationLabelContext.annotationSourceBlockedReason ?? undefined)
    );
    const allowedPolygonOutputs = $derived(
        getAllowedPolygonOutputs({
            isOnAnnotationDetailsView: annotationLabelContext.isOnAnnotationDetailsView ?? false,
            canSegment: showSegmentationTool
        })
    );
    const CREATE_TOOLS: ToolbarStatus[] = [
        'bounding-box',
        'polygon',
        'brush',
        'slic',
        'smart-select',
        'find-instances',
        'label-with-model'
    ];

    const items = $derived<ToolbarItem[]>([
        {
            id: 'cursor',
            label: 'Selection',
            icon: MousePointer,
            shortcut: $settingsStore.key_toolbar_selection,
            action: 'select'
        },
        {
            id: 'drag',
            label: 'Drag',
            icon: Hand,
            shortcut: $settingsStore.key_toolbar_drag,
            action: 'pan',
            hint: 'Hold Space to pan temporarily'
        },
        {
            id: 'bounding-box',
            label: 'Bounding Box Tool',
            icon: VectorSquareIcon,
            shortcut: $settingsStore.key_toolbar_bounding_box,
            action: 'draw',
            visible: !annotationLabelContext.isOnAnnotationDetailsView,
            disabledReason: createToolDisabledReason
        },
        {
            id: 'polygon',
            label: 'Polygon tool',
            icon: Pentagon,
            shortcut: $settingsStore.key_toolbar_polygon,
            action: 'draw',
            hint: 'Draws a polygon, or a polygon area of a mask.',
            visible: allowedPolygonOutputs.length > 0,
            disabledReason: createToolDisabledReason
        },
        {
            id: 'brush',
            label: 'Mask brush',
            icon: Brush,
            shortcut: $settingsStore.key_toolbar_segmentation_mask,
            action: 'paint',
            visible: showSegmentationTool,
            disabledReason: createToolDisabledReason
        },
        {
            id: 'slic',
            label: 'Superpixel brush',
            icon: Bot,
            shortcut: $settingsStore.key_toolbar_slic ?? 'a',
            action: 'activate',
            hint: 'Build a mask by selecting image regions.',
            visible: showSegmentationTool && slicAvailable,
            disabledReason: createToolDisabledReason
        },
        {
            id: 'smart-select',
            label: 'Select object',
            icon: LassoSelect,
            dividerBefore: true,
            hint: 'Click an object or drag a box around it.',
            visible: showAssistedLabelingTools,
            disabledReason: createToolDisabledReason
        },
        {
            id: 'find-instances',
            label: 'Find objects',
            icon: Search,
            hint: 'Find objects by description.',
            visible: showAssistedLabelingTools,
            disabledReason: createToolDisabledReason
        },
        {
            id: 'label-with-model',
            label: 'Auto-label',
            icon: ScanEye,
            hint: 'Suggests annotations from your own model.',
            visible: showLabelWithModelTool,
            disabledReason: createToolDisabledReason
        }
    ]);

    function shouldHandleShortcut(e: KeyboardEvent): boolean {
        if (isOverlayTarget(e.target)) return false;

        if (e.code === 'Space') {
            isSpacePressed = true;
            return false;
        }

        if (isSpacePressed) return false;

        return true;
    }

    // Reset space tracking on keyup and window blur.
    onMount(() => {
        const onKeyUp = (e: KeyboardEvent) => {
            if (e.code === 'Space') isSpacePressed = false;
        };
        const onWindowBlur = () => {
            isSpacePressed = false;
        };
        window.addEventListener('keyup', onKeyUp);
        window.addEventListener('blur', onWindowBlur);
        return () => {
            window.removeEventListener('keyup', onKeyUp);
            window.removeEventListener('blur', onWindowBlur);
        };
    });

    const resetDrawing = () => {
        setAnnotationType(null);
        setLastCreatedAnnotationId(null);
        setIsDrawing(false);
        setIsErasing(false);
    };

    type DrawingToolStatus = 'bounding-box' | 'brush' | 'slic';

    const isDrawingToolStatus = (status: ToolbarStatus): status is DrawingToolStatus =>
        status === 'bounding-box' || status === 'brush' || status === 'slic';

    const keepsSelectionOnCursor = (isPanEndToCursor: boolean) =>
        annotationLabelContext.isOnAnnotationDetailsView || isPanEndToCursor;

    const applyCursorTool = () => {
        resetDrawing();
        setBrushMode('brush');
    };

    const applyPolygonTool = (isPanEnd: boolean) => {
        const annotationType = getPolygonAnnotationType(sampleDetailsToolbarContext.polygon.output);
        setAnnotationType(annotationType);
        // A pan only clears the annotation type. A new polygon can be selected before its refetch.
        if (isPanEnd) return;
        setLastCreatedAnnotationId(null);
        // A mask layer adds to the selected annotation, so it must not be a polygon or a box.
        const keepsSelection =
            annotationLabelContext.isOnAnnotationDetailsView ||
            untrack(() => selectedAnnotationType) === annotationType;
        if (!keepsSelection) setAnnotationId(null);
    };

    const applyDrawingTool = (status: DrawingToolStatus) => {
        setLastCreatedAnnotationId(null);
        if (status === 'brush') {
            setAnnotationType(AnnotationType.SEGMENTATION_MASK);
            return;
        }
        setBrushMode('brush');
        if (status === 'slic') {
            setAnnotationType(AnnotationType.SEGMENTATION_MASK);
        } else if (!annotationLabelContext.isOnAnnotationDetailsView) {
            setAnnotationType(AnnotationType.OBJECT_DETECTION);
        }
    };

    $effect(() => {
        if (!createToolDisabledReason) return;
        // A selected mask stays editable while new annotations are blocked, as the brush allows.
        if (annotationLabelContext.annotationId) return;
        if (CREATE_TOOLS.includes(sampleDetailsToolbarContext.status)) setStatus('cursor');
    });

    // The status that the effect saw last, and the status before the last change to 'drag'.
    let previousStatus: ToolbarStatus | undefined;
    let statusBeforeDrag: ToolbarStatus | undefined;

    // A pan between two uses of the same tool keeps the selection.
    const isPanEndTo = (status: ToolbarStatus) =>
        previousStatus === 'drag' && statusBeforeDrag === status;

    $effect(() => {
        const { status } = sampleDetailsToolbarContext;
        const isPanEnd = isPanEndTo(status);
        if (status === 'drag' && previousStatus !== 'drag') statusBeforeDrag = previousStatus;
        previousStatus = status;
        if (status === 'cursor') {
            if (!keepsSelectionOnCursor(isPanEnd)) setAnnotationId(null);
            applyCursorTool();
        } else if (isDrawingToolStatus(status)) {
            applyDrawingTool(status);
        } else if (status === 'polygon') {
            applyPolygonTool(isPanEnd);
        } else if (status === 'drag') {
            setAnnotationType(null);
        } else if (isAssistedLabelingStatus(status)) {
            resetDrawing();
        }
    });

    const activateBoundingBox = () => {
        if (annotationLabelContext.isOnAnnotationDetailsView) return;

        setStatus('bounding-box');
        setAnnotationType(AnnotationType.OBJECT_DETECTION);
        setAnnotationId(null);
        setLastCreatedAnnotationId(null);
    };

    // The status effect applies the output, also when the popup changes it.
    const activatePolygon = () => {
        setPolygonOutput(
            getPolygonOutputOnActivate({
                selectedType: selectedAnnotationType,
                lastOutput: sampleDetailsToolbarContext.polygon.output,
                allowedOutputs: allowedPolygonOutputs
            })
        );
        setStatus('polygon');
    };

    const activateBrush = () => {
        if (!showSegmentationTool) return;

        setStatus('brush');
        setAnnotationType(AnnotationType.SEGMENTATION_MASK);
        if (!annotationLabelContext.isOnAnnotationDetailsView) setAnnotationId(null);
        setLastCreatedAnnotationId(null);
    };

    const activateSlic = (trigger: ToolbarTrigger) => {
        if (
            !showSegmentationTool ||
            !slicAvailable ||
            annotationLabelContext.isDrawing ||
            isPending
        )
            return;

        const shouldKeepSelectedAnnotation =
            annotationLabelContext.annotationId != null &&
            annotationLabelContext.annotationType === AnnotationType.SEGMENTATION_MASK;

        setStatus('slic');
        setAnnotationType(AnnotationType.SEGMENTATION_MASK);
        if (
            !annotationLabelContext.isOnAnnotationDetailsView &&
            (trigger === 'shortcut' || !shouldKeepSelectedAnnotation)
        ) {
            setAnnotationId(null);
        }
        setLastCreatedAnnotationId(null);
    };

    function onToolChange(tool: string, trigger: ToolbarTrigger) {
        switch (tool) {
            case 'cursor':
                setStatus('cursor');
                break;
            case 'drag':
                setStatus('drag');
                break;
            case 'bounding-box':
                activateBoundingBox();
                break;
            case 'polygon':
                activatePolygon();
                break;
            case 'brush':
                activateBrush();
                break;
            case 'slic':
                activateSlic(trigger);
                break;
            case 'smart-select':
            case 'find-instances':
            case 'label-with-model':
                setStatus(tool);
                break;
        }
    }
</script>

<Toolbar
    {items}
    activeTool={sampleDetailsToolbarContext.status}
    {onToolChange}
    {shouldHandleShortcut}
/>
