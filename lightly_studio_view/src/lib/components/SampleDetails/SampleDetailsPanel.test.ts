import { fireEvent, render, screen } from '@testing-library/svelte';
import { createRawSnippet, flushSync } from 'svelte';
import { writable } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { workflowFile } from '$lib/components/Workflow/workflowFile.fixture';
import type { useWorkflowFileContext } from '$lib/contexts/WorkflowFile.svelte';

const mockToolbarContext: {
    status: string;
    panFrom?: string;
    brush: { mode: string; size: number };
} = { status: 'cursor', brush: { mode: 'brush', size: 100 } };
const lastAnnotationBrushDiameter = writable<Record<string, number>>({});

const mockAnnotationLabelContext: Record<string, unknown> = {};
const isEditingMode = writable(false);
const isSampleDetailsSidePanelCollapsed = writable(false);
const toggleSampleSelection = vi.fn();
const handleEscape = vi.fn();
const deleteWithUndo = vi.fn().mockResolvedValue(true);
let userRole: string | undefined = 'labeler';
let workflow: Partial<NonNullable<ReturnType<typeof useWorkflowFileContext>>> | undefined;
vi.mock('$lib/contexts/SampleDetailsToolbar.svelte', async (importOriginal) => ({
    ...(await importOriginal<typeof import('$lib/contexts/SampleDetailsToolbar.svelte')>()),
    createSampleDetailsToolbarContext: () => mockToolbarContext,
    useSampleDetailsToolbarContext: () => ({
        context: mockToolbarContext,
        setStatus: (status: string) => {
            mockToolbarContext.status = status;
        },
        setBrushSize: (size: number) => {
            mockToolbarContext.brush.size = size;
        }
    })
}));

vi.mock('$lib/contexts/SampleDetailsAnnotation.svelte', () => ({
    createAnnotationLabelContext: (initial: Record<string, unknown>) =>
        Object.assign(mockAnnotationLabelContext, initial),
    useAnnotationLabelContext: () => ({ context: mockAnnotationLabelContext })
}));

vi.mock('$lib/contexts/WorkflowFile.svelte', () => ({
    useWorkflowFileContext: () => workflow
}));

vi.mock('$lib/hooks/useGlobalStorage', () => ({
    useGlobalStorage: () => ({
        toggleSampleSelection,
        toggleSampleAnnotationCropSelection: vi.fn(),
        isEditingMode,
        setIsEditingMode: vi.fn(),
        clearReversibleActions: vi.fn(),
        addReversibleAction: vi.fn(),
        reversibleActions: writable([]),
        redoableActions: writable([]),
        undo: vi.fn(),
        redo: vi.fn(),
        lastAnnotationBrushDiameter,
        imageBrightness: writable(0),
        imageContrast: writable(0),
        maskOpacity: writable(0),
        isSampleDetailsSidePanelCollapsed,
        openSampleDetailsSidePanel: vi.fn()
    })
}));

vi.mock('$lib/hooks/useHideAnnotations', () => ({
    useHideAnnotations: () => ({ handleKeyEvent: vi.fn() })
}));

vi.mock('$lib/hooks/useAnnotationSelection/useAnnotationSelection', () => ({
    useAnnotationSelection: () => ({ selectAnnotation: vi.fn() })
}));

vi.mock('$lib/hooks/useAnnotationTarget/useAnnotationTarget.svelte', () => ({
    useAnnotationTarget: vi.fn()
}));

vi.mock('$lib/hooks/useDeleteAnnotationWithUndo/useDeleteAnnotationWithUndo.svelte', () => ({
    useDeleteAnnotationWithUndo: () => ({ deleteWithUndo })
}));

vi.mock('$lib/hooks/useOperatorsDialog/useOperatorsDialog', () => ({
    useOperatorsDialog: () => ({
        openOperatorsDialog: vi.fn(),
        isOperatorsDialogOpen: writable(false)
    })
}));
vi.mock('$lib/hooks/useSettingsDialog/useSettingsDialog', () => ({
    useSettingsDialog: () => ({
        openSettingsDialog: vi.fn(),
        isSettingsDialogOpen: writable(false)
    })
}));
vi.mock('$lib/hooks/useSettings', () => ({
    useSettings: () => ({ settingsStore: writable({ key_toggle_edit_mode: 'e' }) })
}));
vi.mock('$lib/hooks/usePostHog', () => ({
    usePostHog: () => ({ trackEvent: vi.fn() })
}));

vi.mock('$lib/hooks/useAuth/useAuth', () => ({
    default: () => ({ user: userRole ? { role: userRole } : undefined })
}));

vi.mock('$app/navigation', () => ({ afterNavigate: vi.fn() }));
vi.mock('$app/state', () => ({ page: { data: {} } }));

vi.mock('$lib/components', async () => {
    const stub = (await import('./SampleDetailsPanel.stub.svelte')).default;
    return {
        Button: stub,
        Card: stub,
        CardContent: stub,
        SampleDetailsSidePanel: stub,
        SidePanelToggleButton: stub
    };
});
vi.mock('./SampleDetailsImageContainer/SampleDetailsImageContainer.svelte', async () => ({
    default: (await import('./SampleDetailsPanel.stub.svelte')).default
}));

import SampleDetailsPanel from './SampleDetailsPanel.svelte';

const emptySnippet = createRawSnippet(() => ({ render: () => '<div></div>' }));
const defaultProps = {
    sampleId: 'sample-1',
    collectionId: 'collection-1',
    sampleURL: 'http://example.com/image.jpg',
    sample: { width: 100, height: 100, sample_id: 'sample-1' },
    refetch: vi.fn(),
    handleEscape,
    breadcrumb: emptySnippet,
    selectableBox: emptySnippet,
    sidePanelItem: emptySnippet
};

describe('SampleDetailsPanel keyboard shortcuts', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mockToolbarContext.status = 'cursor';
        mockToolbarContext.panFrom = undefined;
        mockToolbarContext.brush.size = 100;
        lastAnnotationBrushDiameter.set({});
        mockAnnotationLabelContext.annotationType = null;
        mockAnnotationLabelContext.annotationId = null;
        mockAnnotationLabelContext.isOnAnnotationDetailsView = false;
        isEditingMode.set(false);
        userRole = 'labeler';
        workflow = undefined;
    });

    it('uses the brush size saved for the collection', () => {
        lastAnnotationBrushDiameter.set({ 'collection-1': 37, 'collection-2': 5 });
        render(SampleDetailsPanel, { props: defaultProps });
        expect(mockToolbarContext.brush.size).toBe(37);
    });

    it('uses the default brush size when nothing is saved for the collection', () => {
        mockToolbarContext.brush.size = 37;
        render(SampleDetailsPanel, { props: defaultProps });
        expect(mockToolbarContext.brush.size).toBe(100);
    });

    it('resets the brush size when switching to a collection with no saved size', async () => {
        lastAnnotationBrushDiameter.set({ 'collection-1': 37 });
        const { rerender } = render(SampleDetailsPanel, { props: defaultProps });
        expect(mockToolbarContext.brush.size).toBe(37);

        await rerender({ ...defaultProps, collectionId: 'collection-2' });
        expect(mockToolbarContext.brush.size).toBe(100);
    });

    it('selects on space and goes back on escape', async () => {
        render(SampleDetailsPanel, { props: defaultProps });
        await fireEvent.keyDown(window, { key: ' ' });
        expect(toggleSampleSelection).toHaveBeenCalledWith('sample-1', 'collection-1');
        await fireEvent.keyDown(window, { key: 'Escape' });
        expect(handleEscape).toHaveBeenCalledOnce();
    });

    it.each(['smart-select', 'find-instances'] as const)(
        'exits %s on escape in editing mode',
        async (status) => {
            isEditingMode.set(true);
            mockToolbarContext.status = status;
            render(SampleDetailsPanel, { props: defaultProps });
            await fireEvent.keyDown(window, { key: 'Escape' });
            expect(mockToolbarContext.status).toBe('cursor');
            expect(handleEscape).not.toHaveBeenCalled();
        }
    );

    it.each([false, true])('ignores fields and dialog buttons with editing=%s', async (editing) => {
        isEditingMode.set(editing);
        const { container } = render(SampleDetailsPanel, { props: defaultProps });
        const targets = document.createElement('div');
        targets.innerHTML = '<input /><div role="dialog"><button>Run</button></div>';
        container.appendChild(targets);
        mockToolbarContext.status = 'bounding-box';
        mockAnnotationLabelContext.annotationType = 'object_detection';
        for (const target of targets.querySelectorAll('input, button')) {
            expect(await fireEvent.keyDown(target, { key: ' ' })).toBe(true);
            await fireEvent.keyUp(target, { key: ' ' });
            await fireEvent.keyDown(target, { key: 'Escape' });
            expect(mockToolbarContext.status).toBe('bounding-box');
            expect(mockAnnotationLabelContext.annotationType).toBe('object_detection');
        }
        expect(toggleSampleSelection).not.toHaveBeenCalled();
        expect(handleEscape).not.toHaveBeenCalled();
    });

    it.each([false, true])('ignores keys on a notice button with editing=%s', async (editing) => {
        isEditingMode.set(editing);
        const notice = createRawSnippet(() => ({ render: () => '<button>Claim</button>' }));
        const { getByRole } = render(SampleDetailsPanel, { props: { ...defaultProps, notice } });
        mockToolbarContext.status = 'bounding-box';
        const button = getByRole('button', { name: 'Claim' });
        expect(await fireEvent.keyDown(button, { key: ' ' })).toBe(true);
        await fireEvent.keyUp(button, { key: ' ' });
        await fireEvent.keyDown(button, { key: 'Escape' });
        expect(toggleSampleSelection).not.toHaveBeenCalled();
        expect(handleEscape).not.toHaveBeenCalled();
        expect(mockToolbarContext.status).toBe('bounding-box');
    });

    it('selects on space when a toolbar button has focus', async () => {
        const { container } = render(SampleDetailsPanel, { props: defaultProps });
        const button = container.appendChild(document.createElement('button'));
        await fireEvent.keyDown(button, { key: ' ' });
        expect(toggleSampleSelection).toHaveBeenCalledWith('sample-1', 'collection-1');
    });

    it('pans on space in editing mode when a toolbar button has focus', async () => {
        isEditingMode.set(true);
        const { container } = render(SampleDetailsPanel, { props: defaultProps });
        const button = container.appendChild(document.createElement('button'));
        mockToolbarContext.status = 'bounding-box';
        await fireEvent.keyDown(button, { key: ' ' });
        expect(mockToolbarContext.status).toBe('drag');
    });

    it.each([false, true])(
        'ignores space on a button that opts out of the shortcut with editing=%s',
        async (editing) => {
            isEditingMode.set(editing);
            const { container } = render(SampleDetailsPanel, { props: defaultProps });
            const button = container.appendChild(document.createElement('button'));
            button.setAttribute('data-ignore-space-shortcut', '');
            mockToolbarContext.status = 'bounding-box';
            expect(await fireEvent.keyDown(button, { key: ' ' })).toBe(true);
            expect(toggleSampleSelection).not.toHaveBeenCalled();
            expect(mockToolbarContext.status).toBe('bounding-box');
        }
    );

    it('restores the active tool when space is released after focus moves to a field', async () => {
        isEditingMode.set(true);
        const { container } = render(SampleDetailsPanel, { props: defaultProps });
        const input = container.appendChild(document.createElement('input'));
        mockToolbarContext.status = 'bounding-box';
        mockAnnotationLabelContext.annotationType = 'object_detection';
        await fireEvent.keyDown(window, { key: ' ' });
        expect(mockToolbarContext.status).toBe('drag');
        await fireEvent.keyUp(input, { key: ' ' });
        expect(mockToolbarContext.status).toBe('bounding-box');
        expect(mockAnnotationLabelContext.annotationType).toBe('object_detection');
    });

    it.each(['polygon', 'bounding-box'])(
        'leaving edit mode resets the %s tool to the cursor',
        (status) => {
            isEditingMode.set(true);
            mockToolbarContext.status = status;
            render(SampleDetailsPanel, { props: defaultProps });

            isEditingMode.set(false);
            flushSync();

            expect(mockToolbarContext.status).toBe('cursor');
        }
    );

    it('leaving edit mode during a Space pan does not restore the tool on Space release', async () => {
        isEditingMode.set(true);
        mockToolbarContext.status = 'polygon';
        render(SampleDetailsPanel, { props: defaultProps });
        await fireEvent.keyDown(window, { key: ' ' });
        expect(mockToolbarContext.status).toBe('drag');

        isEditingMode.set(false);
        flushSync();
        await fireEvent.keyUp(window, { key: ' ' });

        expect(mockToolbarContext.status).toBe('cursor');
        expect(mockToolbarContext.panFrom).toBeUndefined();
    });

    describe('delete shortcut', () => {
        const annotationA1 = {
            sample_id: 'a1',
            parent_sample_id: 'sample-1',
            annotation_collection_id: 'col-1',
            created_at: new Date('2024-01-01T00:00:00Z'),
            annotation_type: 'object_detection' as const,
            annotation_label: { annotation_label_name: 'cat' }
        };

        const renderWithSelectedAnnotation = () => {
            isEditingMode.set(true);
            render(SampleDetailsPanel, {
                props: {
                    ...defaultProps,
                    sample: {
                        ...defaultProps.sample,
                        annotations: [annotationA1]
                    }
                }
            });
            mockAnnotationLabelContext.annotationId = 'a1';
        };

        it('deletes the selected annotation on Delete key', async () => {
            renderWithSelectedAnnotation();

            await fireEvent.keyDown(window, { key: 'Delete' });

            expect(deleteWithUndo).toHaveBeenCalledWith(annotationA1, defaultProps.refetch);
        });

        it('Delete that the edit layer handled does not delete the annotation', async () => {
            renderWithSelectedAnnotation();
            const preventDefault = (event: Event) => event.preventDefault();
            window.addEventListener('keydown', preventDefault, { capture: true });

            await fireEvent.keyDown(window, { key: 'Delete' });
            window.removeEventListener('keydown', preventDefault, { capture: true });

            expect(deleteWithUndo).not.toHaveBeenCalled();
        });

        it('deletes the selected annotation on Backspace key', async () => {
            renderWithSelectedAnnotation();

            await fireEvent.keyDown(window, { key: 'Backspace' });

            expect(deleteWithUndo).toHaveBeenCalledWith(annotationA1, defaultProps.refetch);
        });

        it('does nothing in view mode', async () => {
            mockAnnotationLabelContext.annotationId = 'a1';
            render(SampleDetailsPanel, {
                props: {
                    ...defaultProps,
                    sample: {
                        ...defaultProps.sample,
                        annotations: [annotationA1]
                    }
                }
            });

            await fireEvent.keyDown(window, { key: 'Delete' });

            expect(deleteWithUndo).not.toHaveBeenCalled();
        });

        it('deletes on an accepted batch file for an admin', async () => {
            userRole = 'admin';
            workflow = {
                active: true,
                canEdit: true,
                isError: false,
                file: {
                    ...workflowFile,
                    state: 'accepted',
                    your_role: null,
                    can_edit: true,
                    your_turn: false,
                    allowed_transitions: ['rework'],
                    waiting_for: null
                }
            };
            renderWithSelectedAnnotation();

            await fireEvent.keyDown(window, { key: 'Delete' });

            expect(deleteWithUndo).toHaveBeenCalledWith(annotationA1, defaultProps.refetch);
        });

        it('does nothing on a batch file when it is not the user’s turn', async () => {
            workflow = {
                active: true,
                canEdit: false,
                isError: false,
                file: { ...workflowFile, state: 'in_review', can_edit: false }
            };
            renderWithSelectedAnnotation();

            await fireEvent.keyDown(window, { key: 'Delete' });

            expect(deleteWithUndo).not.toHaveBeenCalled();
        });

        it('does nothing without labeler role', async () => {
            userRole = 'viewer';
            renderWithSelectedAnnotation();

            await fireEvent.keyDown(window, { key: 'Delete' });

            expect(deleteWithUndo).not.toHaveBeenCalled();
        });

        it('does nothing when no annotation is selected', async () => {
            isEditingMode.set(true);
            mockAnnotationLabelContext.annotationId = null;
            render(SampleDetailsPanel, {
                props: {
                    ...defaultProps,
                    sample: {
                        ...defaultProps.sample,
                        annotations: [annotationA1]
                    }
                }
            });

            await fireEvent.keyDown(window, { key: 'Delete' });

            expect(deleteWithUndo).not.toHaveBeenCalled();
        });

        it('does nothing on Cmd+Backspace', async () => {
            renderWithSelectedAnnotation();

            await fireEvent.keyDown(window, { key: 'Backspace', metaKey: true });

            expect(deleteWithUndo).not.toHaveBeenCalled();
        });

        it('does nothing on a held Delete key', async () => {
            renderWithSelectedAnnotation();

            await fireEvent.keyDown(window, { key: 'Delete', repeat: true });

            expect(deleteWithUndo).not.toHaveBeenCalled();
        });

        it('does nothing when typing in a text input', async () => {
            renderWithSelectedAnnotation();
            const input = document.createElement('input');
            document.body.appendChild(input);

            await fireEvent.keyDown(input, { key: 'Delete' });

            expect(deleteWithUndo).not.toHaveBeenCalled();
            input.remove();
        });

        it('does nothing when an overlay is open', async () => {
            renderWithSelectedAnnotation();
            const dialog = document.createElement('div');
            dialog.setAttribute('role', 'dialog');
            const button = document.createElement('button');
            dialog.appendChild(button);
            document.body.appendChild(dialog);

            await fireEvent.keyDown(button, { key: 'Delete' });

            expect(deleteWithUndo).not.toHaveBeenCalled();
            dialog.remove();
        });

        it.each(['bounding-box', 'brush', 'eraser', 'slic', 'smart-select', 'find-instances'])(
            'does nothing when toolbar is in %s state',
            async (status) => {
                mockToolbarContext.status = status;
                renderWithSelectedAnnotation();

                await fireEvent.keyDown(window, { key: 'Delete' });

                expect(deleteWithUndo).not.toHaveBeenCalled();
            }
        );

        it('does nothing on annotation details view', async () => {
            renderWithSelectedAnnotation();
            mockAnnotationLabelContext.isOnAnnotationDetailsView = true;

            await fireEvent.keyDown(window, { key: 'Delete' });

            expect(deleteWithUndo).not.toHaveBeenCalled();
        });

        it.each(['drag', 'polygon'])('deletes in %s toolbar state', async (status) => {
            mockToolbarContext.status = status;
            renderWithSelectedAnnotation();

            await fireEvent.keyDown(window, { key: 'Delete' });

            expect(deleteWithUndo).toHaveBeenCalledWith(annotationA1, defaultProps.refetch);
        });
    });
});

describe('SampleDetailsPanel batch context', () => {
    beforeEach(() => {
        isEditingMode.set(false);
        userRole = 'labeler';
    });

    it('shows no read-only banner to an admin editing an accepted file', () => {
        workflow = {
            active: true,
            canEdit: true,
            isError: false,
            file: {
                ...workflowFile,
                state: 'accepted',
                your_role: null,
                can_edit: true,
                your_turn: false,
                allowed_transitions: ['rework'],
                waiting_for: null
            }
        };

        render(SampleDetailsPanel, { props: defaultProps });

        expect(screen.getByTestId('workflow-state-badge')).toHaveTextContent('Accepted');
        expect(screen.getByTestId('workflow-turn')).toHaveTextContent('Done');
        expect(screen.queryByRole('status')).not.toBeInTheDocument();
    });

    it('shows the file state, whose turn it is, and why the file is read-only', () => {
        workflow = {
            active: true,
            canEdit: false,
            isError: false,
            file: {
                ...workflowFile,
                state: 'in_review',
                can_edit: false,
                your_turn: false,
                waiting_for: 'marta@example.com'
            }
        };

        render(SampleDetailsPanel, { props: defaultProps });

        expect(screen.getByTestId('workflow-state-badge')).toHaveTextContent('In review');
        expect(screen.getByTestId('workflow-turn')).toHaveTextContent(
            'Waiting for marta@example.com'
        );
        expect(screen.getByRole('status')).toHaveTextContent(
            'You submitted this file. It’s read-only while marta@example.com reviews it.'
        );
    });

    it('submits the labeler’s file for review from the header', async () => {
        const transition = vi.fn().mockResolvedValue(undefined);
        workflow = {
            active: true,
            canEdit: true,
            isError: false,
            transitioning: false,
            transition,
            file: workflowFile
        };

        render(SampleDetailsPanel, { props: defaultProps });
        await fireEvent.click(screen.getByRole('button', { name: 'Submit for review' }));

        expect(transition).toHaveBeenCalledWith('in_review');
    });

    it('keeps the file read-only when the batch cannot be loaded', () => {
        workflow = { active: true, canEdit: false, isError: true };

        render(SampleDetailsPanel, { props: defaultProps });

        expect(screen.getByRole('alert')).toHaveTextContent(
            'Could not load the batch for this file. It stays read-only.'
        );
    });

    it('shows no workflow overlays outside a batch', () => {
        workflow = undefined;

        render(SampleDetailsPanel, { props: defaultProps });

        expect(screen.queryByTestId('workflow-file-status')).not.toBeInTheDocument();
        expect(screen.queryByRole('status')).not.toBeInTheDocument();
    });
});

describe('SampleDetailsPanel annotation locks', () => {
    it('clears the locks when the sample changes in the mounted panel', async () => {
        const { rerender } = render(SampleDetailsPanel, { props: defaultProps });
        mockAnnotationLabelContext.lockedAnnotationIds = new Set(['mask-a1', 'mask-a2']);

        await rerender({
            ...defaultProps,
            sampleId: 'sample-2',
            sample: { width: 100, height: 100, sample_id: 'sample-2' }
        });
        await rerender(defaultProps);

        expect(mockAnnotationLabelContext.lockedAnnotationIds).toEqual(new Set());
    });
});

describe('SampleDetailsPanel notice', () => {
    it('renders the notice between the header and the sample', () => {
        const notice = createRawSnippet(() => ({ render: () => '<p>Notice</p>' }));
        const selectableBox = createRawSnippet(() => ({
            render: () => '<div data-testid="sample-image"></div>'
        }));
        const { getByRole, getByTestId, getByText } = render(SampleDetailsPanel, {
            props: { ...defaultProps, notice, selectableBox }
        });

        const noticeElement = getByText('Notice');
        expect(getByRole('separator').compareDocumentPosition(noticeElement)).toBe(
            Node.DOCUMENT_POSITION_FOLLOWING
        );
        expect(noticeElement.compareDocumentPosition(getByTestId('sample-image'))).toBe(
            Node.DOCUMENT_POSITION_FOLLOWING
        );
    });
});
