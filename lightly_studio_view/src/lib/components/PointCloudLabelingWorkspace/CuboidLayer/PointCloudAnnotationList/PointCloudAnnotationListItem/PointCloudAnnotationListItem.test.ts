import { render, screen, fireEvent } from '@testing-library/svelte';
import { describe, expect, it, vi, type Mock } from 'vitest';
import { createAnnotationFixture } from '#lib/components/PointCloudLabelingWorkspace/domain/domain.testHelpers.ts';
import PointCloudAnnotationListItem from './PointCloudAnnotationListItem.svelte';

vi.mock('#lib/hooks/useAnnotationLabels/useAnnotationLabels.ts', () => ({
    useAnnotationLabels: vi.fn(() => ({ data: [] }))
}));

vi.mock(
    '#lib/components/PointCloudLabelingWorkspace/pointCloudWorkspaceLayoutContext.svelte.ts',
    () => ({
        usePointCloudWorkspaceLayoutContext: () => () => ({
            datasetId: 'dataset-1',
            isTrackLocked: () => false
        })
    })
);
vi.mock('#lib/hooks/useTracks/useTracks.svelte.ts', () => ({
    useTracks: () => ({ data: [], refetch: vi.fn() })
}));
vi.mock('#lib/hooks/useUpdateAnnotationsMutation/useUpdateAnnotationsMutation.ts', () => ({
    useUpdateAnnotationsMutation: () => ({ updateAnnotations: vi.fn() })
}));
vi.mock('#lib/hooks/useUpdateTrackMutation/useUpdateTrackMutation.svelte.ts', () => ({
    useUpdateTrackMutation: () => ({ updateParentTrack: vi.fn(), isPending: false })
}));

const cuboid = createAnnotationFixture();

const defaultProps = {
    cuboid,
    color: '#3366ff',
    className: 'Vehicle',
    isSelected: false,
    onToggle: vi.fn()
};

describe('PointCloudAnnotationListItem', () => {
    it.each([false, true])(
        'shows the attribute values of an expanded cuboid as text (editable: %s)',
        (editable) => {
            render(PointCloudAnnotationListItem, {
                props: {
                    ...defaultProps,
                    isSelected: true,
                    editable,
                    cuboid: {
                        ...cuboid,
                        attributeValues: [
                            {
                                attribute: { attribute_id: 'parked-id', name: 'parked' },
                                option: { attribute_option_id: 'yes-id', name: 'yes' },
                                source: 'inherited'
                            },
                            {
                                attribute: { attribute_id: 'visibility-id', name: 'visibility' },
                                option: { attribute_option_id: 'good-id', name: 'good' },
                                source: 'set'
                            }
                        ]
                    }
                }
            });

            const lines = screen.getAllByTestId('attribute-value');
            expect(lines).toHaveLength(2);
            expect(lines[0]).toHaveTextContent('parked: yes from an earlier frame');
            expect(lines[1]).toHaveTextContent('visibility: good');
            expect(lines[1]).not.toHaveTextContent('from an earlier frame');
        }
    );

    it('shows no attribute values while the cuboid is collapsed', () => {
        render(PointCloudAnnotationListItem, {
            props: {
                ...defaultProps,
                cuboid: {
                    ...cuboid,
                    attributeValues: [
                        {
                            attribute: { attribute_id: 'parked-id', name: 'parked' },
                            option: { attribute_option_id: 'yes-id', name: 'yes' },
                            source: 'set'
                        }
                    ]
                }
            }
        });

        expect(screen.queryByTestId('attribute-value')).not.toBeInTheDocument();
    });

    it('shows no attribute values for a cuboid without them', () => {
        render(PointCloudAnnotationListItem, {
            props: {
                ...defaultProps,
                isSelected: true
            }
        });

        expect(screen.queryByTestId('attribute-value')).not.toBeInTheDocument();
    });

    it('renders the class name and toggle button', () => {
        render(PointCloudAnnotationListItem, { props: defaultProps });

        expect(screen.getByText('Vehicle')).toBeInTheDocument();
        expect(screen.getByTestId('point-cloud-annotation-list-row')).toBeInTheDocument();
    });

    it('calls onToggle with the cuboid id when the row is clicked', () => {
        const onToggle = vi.fn();
        render(PointCloudAnnotationListItem, { props: { ...defaultProps, onToggle } });

        fireEvent.click(screen.getByTestId('point-cloud-annotation-list-row'));

        expect(onToggle).toHaveBeenCalledWith(cuboid.id);
    });

    it('calls onToggle with the cuboid id when the row is clicked in edit mode', () => {
        const onToggle = vi.fn();
        render(PointCloudAnnotationListItem, {
            props: { ...defaultProps, editable: true, isSelected: true, onToggle }
        });

        const row = screen.getByTestId('point-cloud-annotation-list-row');
        expect(row).toHaveAttribute('aria-expanded', 'true');

        fireEvent.click(row);

        expect(onToggle).toHaveBeenCalledWith(cuboid.id);
    });

    it('shows the points inside the selected cuboid', () => {
        // The fixture cuboid spans x 8..12, y -3..-1, z 0..2.
        const pointBatch = {
            positions: new Float32Array([10, -2, 1, 11.9, -2, 1, 13, -2, 1]),
            intensities: new Float32Array([0, 0, 0]),
            count: 3
        };
        render(PointCloudAnnotationListItem, {
            props: { ...defaultProps, isSelected: true, pointBatch }
        });

        expect(screen.getByTestId('point-cloud-annotation-point-count')).toHaveTextContent(/^2$/);
    });

    it('does not show annotation details when not selected', () => {
        render(PointCloudAnnotationListItem, { props: defaultProps });

        expect(screen.queryByTestId('point-cloud-annotation-details')).not.toBeInTheDocument();
    });

    it('shows annotation details when selected', () => {
        render(PointCloudAnnotationListItem, {
            props: { ...defaultProps, isSelected: true }
        });

        expect(screen.getByTestId('point-cloud-annotation-details')).toBeInTheDocument();
    });

    it('calls onCuboidTransform with the geometry change when annotation is committed', async () => {
        const onCuboidTransform = vi.fn();
        render(PointCloudAnnotationListItem, {
            props: { ...defaultProps, isSelected: true, editable: true, onCuboidTransform }
        });

        const input = screen.getByRole('spinbutton', { name: 'location x' });
        fireEvent.focus(input);
        fireEvent.input(input, { target: { value: '99' } });
        fireEvent.blur(input);

        expect(onCuboidTransform).toHaveBeenCalledWith(
            expect.objectContaining({
                annotationId: cuboid.id,
                frameId: cuboid.frameId,
                center: [99, -2, 1]
            })
        );
    });

    it('applies the dimensions of the cuboid to its track', async () => {
        const onApplyDimensions = vi.fn();
        render(PointCloudAnnotationListItem, {
            props: { ...defaultProps, isSelected: true, editable: true, onApplyDimensions }
        });

        await fireEvent.click(screen.getByRole('button', { name: 'Apply dimensions to track' }));

        expect(onApplyDimensions).toHaveBeenCalledExactlyOnceWith({
            annotationId: cuboid.id,
            trackId: 'track-0',
            annotationSourceId: 'ground-truth'
        });
    });

    it('hides the apply button for a cuboid without a track', () => {
        render(PointCloudAnnotationListItem, {
            props: {
                ...defaultProps,
                cuboid: { ...cuboid, trackId: null },
                isSelected: true,
                editable: true,
                onApplyDimensions: vi.fn()
            }
        });

        expect(
            screen.queryByRole('button', { name: 'Apply dimensions to track' })
        ).not.toBeInTheDocument();
    });

    it('uses the current annotation prop as base after a viewport drag updates the geometry', async () => {
        const onCuboidTransform: Mock = vi.fn();
        const { rerender } = render(PointCloudAnnotationListItem, {
            props: { ...defaultProps, isSelected: true, editable: true, onCuboidTransform }
        });

        // Panel sets X=99 and commits.
        const xInput = screen.getByRole('spinbutton', { name: 'location x' });
        fireEvent.focus(xInput);
        fireEvent.input(xInput, { target: { value: '99' } });
        fireEvent.blur(xInput);

        // Viewport drag updates the annotation prop (as $annotations would after transforms.commit).
        const draggedCuboid = { ...cuboid, center: [-20.69, 12.12, 0] as [number, number, number] };
        await rerender({
            ...defaultProps,
            cuboid: draggedCuboid,
            isSelected: true,
            editable: true,
            onCuboidTransform
        });

        // Second panel commit: L=12. Must build from drag geometry, not the first panel commit.
        const lInput = screen.getByRole('spinbutton', { name: 'dimension l' });
        fireEvent.focus(lInput);
        fireEvent.input(lInput, { target: { value: '12' } });
        fireEvent.blur(lInput);

        expect(onCuboidTransform).toHaveBeenLastCalledWith(
            expect.objectContaining({
                center: [-20.69, 12.12, 0],
                size: [12, cuboid.size[1], cuboid.size[2]]
            })
        );
    });

    describe('lock', () => {
        // Three each for location, dimensions and rotation.
        const GEOMETRY_FIELD_COUNT = 9;
        const lockProps = {
            ...defaultProps,
            cuboid: { ...cuboid, trackId: 'track-1' },
            isSelected: true,
            editable: true,
            onDelete: vi.fn(),
            onApplyDimensions: vi.fn(),
            onToggleLock: vi.fn()
        };
        const queryEditControls = () => [
            ...screen.queryAllByRole('spinbutton'),
            ...screen.queryAllByRole('textbox'),
            ...screen.queryAllByRole('combobox'),
            ...screen.queryAllByRole('button', {
                name: /Delete annotation|Apply dimensions to track/
            })
        ];

        it('toggles the lock of the cuboid', async () => {
            const onToggleLock = vi.fn();
            render(PointCloudAnnotationListItem, { props: { ...lockProps, onToggleLock } });

            await fireEvent.click(
                screen.getByRole('button', { name: 'Lock annotation on all frames' })
            );

            expect(onToggleLock).toHaveBeenCalledExactlyOnceWith(lockProps.cuboid);
        });

        it('is read-only while locked', async () => {
            const { rerender } = render(PointCloudAnnotationListItem, { props: lockProps });
            expect(screen.getAllByRole('spinbutton')).toHaveLength(GEOMETRY_FIELD_COUNT);
            expect(screen.getAllByRole('combobox').length).toBeGreaterThan(0);
            expect(
                screen.getByRole('button', { name: 'Apply dimensions to track' })
            ).toBeInTheDocument();

            await rerender({ ...lockProps, isLocked: true });

            expect(queryEditControls()).toEqual([]);
            expect(screen.getByText('Vehicle')).toBeInTheDocument();
            expect(screen.getByText('Location:')).toBeInTheDocument();
            expect(
                screen.getByRole('button', { name: 'Unlock annotation on all frames' })
            ).toBeInTheDocument();
        });

        it('can be selected while locked', async () => {
            const onToggle = vi.fn();
            render(PointCloudAnnotationListItem, {
                props: { ...lockProps, isLocked: true, onToggle }
            });

            await fireEvent.click(screen.getByTestId('point-cloud-annotation-list-row'));

            expect(onToggle).toHaveBeenCalledWith(cuboid.id);
        });

        it('has no lock button outside edit mode', () => {
            render(PointCloudAnnotationListItem, {
                props: { ...lockProps, editable: false, isLocked: true }
            });

            expect(screen.queryByRole('button', { name: /lock annotation/i })).toBeNull();
        });
    });
});
