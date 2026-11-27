import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import TrackTimelineRows from './TrackTimelineRows.svelte';
import type {
    SequenceTrackView,
    TrackQualityView,
    TrackQualityWarningView
} from '$lib/api/lightly_studio_local/types.gen';

const track = {
    object_track_id: 'track-1',
    object_track_number: 1,
    annotation_source_id: 'source',
    annotation_source_name: 'ground_truth',
    annotation_label_name: 'truck',
    annotations: [0, 1, 3].map((seq_number) => ({
        seq_number,
        annotation_id: `annotation-${seq_number}`,
        annotation_source_id: 'source',
        frame_id: 'odom',
        interpolated: seq_number === 1
    }))
};

const defaultProps = {
    ticks: [0, 1, 2, 3].map((seq_number) => ({ seq_number, timestamp_ns: null })),
    tracks: [track],
    selectedAnnotationId: null,
    onSelectAnnotation: vi.fn(),
    onSelectTick: vi.fn()
};

// jsdom has no PointerEvent, so pointer events are sent as mouse events with a pointer name.
const pointer = (element: HTMLElement, type: string, clientX = 0) =>
    fireEvent(element, new MouseEvent(type, { bubbles: true, clientX }));

describe('TrackTimelineRows', () => {
    it('draws one run per stretch of drawn or interpolated annotations', () => {
        render(TrackTimelineRows, { props: defaultProps });

        expect(screen.getByRole('group', { name: 'Track annotation legend' })).toBeTruthy();
        expect(screen.getByText('Drawn annotation')).toBeTruthy();
        expect(screen.getByText('Interpolated annotation')).toBeTruthy();
        const runs = screen.getAllByTitle(/^Frames? \d/);
        expect(runs.map((run) => run.getAttribute('title'))).toEqual([
            'Frame 1 · drawn',
            'Frame 2 · interpolated',
            'Frame 4 · drawn'
        ]);
    });

    it('selects the annotation of the clicked tick', async () => {
        const onSelectTick = vi.fn();
        const onSelectAnnotation = vi.fn();
        render(TrackTimelineRows, {
            props: { ...defaultProps, onSelectTick, onSelectAnnotation }
        });
        const row = screen.getByLabelText('Select truck track 1 position');
        vi.spyOn(row, 'getBoundingClientRect').mockReturnValue({
            left: 0,
            width: 400
        } as DOMRect);

        await fireEvent.click(row, { clientX: 350 });

        expect(onSelectTick).toHaveBeenCalledWith(3);
        expect(onSelectAnnotation).toHaveBeenCalledWith('annotation-3');
    });

    it('offers to start a track only when a cuboid can start one, even without tracks', async () => {
        const onStartTrack = vi.fn();
        const { rerender } = render(TrackTimelineRows, {
            props: { ...defaultProps, tracks: [] }
        });
        expect(screen.queryByText('Start track from selected cuboid')).toBeNull();

        await rerender({ ...defaultProps, tracks: [], onStartTrack });
        await fireEvent.click(screen.getByText('Start track from selected cuboid'));

        expect(onStartTrack).toHaveBeenCalledOnce();
    });

    it('offers to add a track while editing and shows a hint once armed', async () => {
        const onAddTrack = vi.fn();
        const { rerender } = render(TrackTimelineRows, {
            props: { ...defaultProps, tracks: [] }
        });
        expect(screen.queryByText('Add object track')).toBeNull();

        await rerender({ ...defaultProps, tracks: [], onAddTrack });
        await fireEvent.click(screen.getByText('Add object track'));
        expect(onAddTrack).toHaveBeenCalledOnce();
        expect(screen.queryByText(/place the first cuboid/)).toBeNull();

        await rerender({ ...defaultProps, tracks: [], onAddTrack, isAddingTrack: true });
        expect(screen.getByText('Cancel')).toBeTruthy();
        expect(screen.getByText(/place the first cuboid/)).toBeTruthy();
    });

    describe('extending a track', () => {
        const wideTrack = {
            ...track,
            annotations: [2, 3].map((seq_number) => ({
                seq_number,
                annotation_id: `annotation-${seq_number}`,
                annotation_source_id: 'source',
                frame_id: 'odom',
                interpolated: false
            }))
        };
        const props = {
            ...defaultProps,
            ticks: [0, 1, 2, 3, 4, 5].map((seq_number) => ({ seq_number, timestamp_ns: null })),
            tracks: [wideTrack]
        };

        const mockBar = (container: HTMLElement) => {
            const bar = container.querySelector(
                '[data-track-id] [data-testid="track-bar"]'
            ) as HTMLElement;
            vi.spyOn(bar, 'getBoundingClientRect').mockReturnValue({
                left: 0,
                width: 600
            } as DOMRect);
        };

        it('shows no handles unless extending is enabled', () => {
            render(TrackTimelineRows, { props });
            expect(screen.queryByTestId('track-extend-end')).toBeNull();
        });

        it('previews and commits an outward drag of the end handle', async () => {
            const onExtendTrack = vi.fn();
            const onExtendStart = vi.fn();
            const onExtendEnd = vi.fn();
            const { container } = render(TrackTimelineRows, {
                props: { ...props, onExtendTrack, onExtendStart, onExtendEnd }
            });
            mockBar(container);
            const handle = screen.getByTestId('track-extend-end');

            await pointer(handle, 'pointerdown', 400);
            await pointer(handle, 'pointermove', 600);
            expect(screen.getByTestId('track-extend-preview')).toBeTruthy();
            expect(screen.getByRole('tooltip')).toHaveTextContent('Ticks 3–6');
            expect(handle).toHaveStyle({ left: '100%' });
            await pointer(handle, 'pointerup');

            expect(onExtendStart).toHaveBeenCalledOnce();
            expect(onExtendEnd).toHaveBeenCalledOnce();
            expect(onExtendTrack).toHaveBeenCalledWith(wideTrack, 2, 5);
            expect(screen.queryByTestId('track-extend-preview')).toBeNull();
            expect(screen.queryByRole('tooltip')).toBeNull();
        });

        it('shrinks the track when the start handle is dragged inside it', async () => {
            const onExtendTrack = vi.fn();
            const { container } = render(TrackTimelineRows, {
                props: { ...props, onExtendTrack }
            });
            mockBar(container);
            const handle = screen.getByTestId('track-extend-start');

            await pointer(handle, 'pointerdown', 200);
            await pointer(handle, 'pointermove', 450);
            await pointer(handle, 'pointerup');

            expect(onExtendTrack).toHaveBeenCalledWith(wideTrack, 3, 3);
        });

        it('cancels the drag without committing', async () => {
            const onExtendTrack = vi.fn();
            const onExtendEnd = vi.fn();
            const { container } = render(TrackTimelineRows, {
                props: { ...props, onExtendTrack, onExtendEnd }
            });
            mockBar(container);
            const handle = screen.getByTestId('track-extend-end');

            await pointer(handle, 'pointerdown', 400);
            await pointer(handle, 'pointermove', 590);
            await pointer(handle, 'pointercancel');

            expect(onExtendTrack).not.toHaveBeenCalled();
            expect(onExtendEnd).toHaveBeenCalledOnce();
        });
    });

    describe('deleting a track', () => {
        it('shows no close button unless deleting is enabled', () => {
            render(TrackTimelineRows, { props: defaultProps });
            expect(screen.queryByLabelText('Delete truck track 1')).toBeNull();
        });

        it('asks for confirmation with the cuboid count before deleting', async () => {
            const onDeleteTrack = vi.fn().mockResolvedValue(undefined);
            render(TrackTimelineRows, { props: { ...defaultProps, onDeleteTrack } });

            await fireEvent.click(screen.getByLabelText('Delete truck track 1'));
            expect(onDeleteTrack).not.toHaveBeenCalled();
            expect(screen.getByText('3 cuboids')).toBeTruthy();

            await fireEvent.click(screen.getByText('Delete track and 3 cuboids'));

            expect(onDeleteTrack).toHaveBeenCalledWith(track);
        });

        it('does not delete when the dialog is cancelled', async () => {
            const onDeleteTrack = vi.fn();
            render(TrackTimelineRows, { props: { ...defaultProps, onDeleteTrack } });

            await fireEvent.click(screen.getByLabelText('Delete truck track 1'));
            await fireEvent.click(screen.getByText('Cancel'));

            expect(onDeleteTrack).not.toHaveBeenCalled();
        });
    });

    describe('with many tracks', () => {
        const manyTracks: SequenceTrackView[] = Array.from({ length: 14 }, (_, index) => ({
            ...track,
            object_track_id: `track-${index + 1}`,
            object_track_number: index + 1
        }));
        const props = { ...defaultProps, tracks: manyTracks, sequenceId: 'sequence-1' };

        it('lists the first ten tracks and says how many are shown', () => {
            localStorage.clear();
            const { container } = render(TrackTimelineRows, { props });

            expect(container.querySelectorAll('[data-track-id]')).toHaveLength(10);
            expect(screen.getByText(/Showing 10 of 14 tracks/)).toBeTruthy();
        });

        it('does not list the track of the selected annotation when it is not chosen', () => {
            localStorage.clear();
            localStorage.setItem(
                'lightlyStudio_trackTimelineVisibleTracks_sequence-1',
                JSON.stringify(
                    manyTracks.slice(0, 10).map((item) => `${item.object_track_id}-source`)
                )
            );
            const { container } = render(TrackTimelineRows, {
                props: {
                    ...props,
                    tracks: manyTracks.map((item) => ({
                        ...item,
                        annotations: item.annotations.map((annotation) => ({
                            ...annotation,
                            annotation_id: `${item.object_track_id}-${annotation.annotation_id}`
                        }))
                    })),
                    selectedAnnotationId: 'track-14-annotation-0'
                }
            });

            expect(container.querySelectorAll('[data-track-id]')).toHaveLength(10);
            expect(container.querySelector('[data-track-id="track-14"]')).toBeNull();
        });

        it('shows only the stored tracks for this sequence', () => {
            localStorage.setItem(
                'lightlyStudio_trackTimelineVisibleTracks_sequence-1',
                JSON.stringify(['track-12-source', 'track-13-source'])
            );
            const { container } = render(TrackTimelineRows, { props });

            expect(
                [...container.querySelectorAll('[data-track-id]')].map((row) =>
                    row.getAttribute('data-track-id')
                )
            ).toEqual(['track-12', 'track-13']);
            expect(screen.getByText(/Showing 2 of 14 tracks/)).toBeTruthy();
            localStorage.clear();
        });

        it('keeps a newly added track listed', async () => {
            localStorage.clear();
            const { container, rerender } = render(TrackTimelineRows, { props });

            await rerender({
                ...props,
                tracks: [
                    ...manyTracks,
                    { ...track, object_track_id: 'track-15', object_track_number: 15 }
                ]
            });

            expect(container.querySelector('[data-track-id="track-15"]')).toBeTruthy();
            expect(container.querySelectorAll('[data-track-id]')).toHaveLength(11);
        });
    });

    describe('frame tags', () => {
        it('hides the frame tag tracks panel from its close button', async () => {
            const onHideFrameTags = vi.fn();
            render(TrackTimelineRows, {
                props: { ...defaultProps, tracks: [], showFrameTags: true, onHideFrameTags }
            });

            await fireEvent.click(screen.getByRole('button', { name: 'Hide frame tag tracks' }));

            expect(onHideFrameTags).toHaveBeenCalledOnce();
        });

        it('hides the object tracks panel from its close button', async () => {
            const onHideObjectTracks = vi.fn();
            render(TrackTimelineRows, { props: { ...defaultProps, onHideObjectTracks } });

            await fireEvent.click(screen.getByRole('button', { name: 'Hide object tracks' }));

            expect(onHideObjectTracks).toHaveBeenCalledOnce();
        });

        it('draws no object tracks while the panel is hidden', () => {
            render(TrackTimelineRows, { props: { ...defaultProps, showObjectTracks: false } });

            expect(screen.queryByTestId('object-track-rows')).toBeNull();
        });

        it('draws the frame tag rows while frame tags are shown', () => {
            render(TrackTimelineRows, {
                props: {
                    ...defaultProps,
                    showFrameTags: true,
                    onHideFrameTags: vi.fn(),
                    frameTags: [{ tag_id: 'tag-1', name: 'occluded', seq_numbers: [2] }]
                }
            });

            expect(screen.getByTitle('occluded · Frame 3')).toBeTruthy();
        });

        it('can resize the frame tag rows without tracks', () => {
            render(TrackTimelineRows, {
                props: {
                    ...defaultProps,
                    tracks: [],
                    showFrameTags: true,
                    frameTags: [{ tag_id: 'tag-1', name: 'occluded', seq_numbers: [2] }]
                }
            });

            expect(screen.getByTitle('occluded · Frame 3')).toBeTruthy();
            expect(screen.getByTestId('track-rows-resizer')).toBeTruthy();
        });

        it('hides the frame tag rows while frame tags are not shown', () => {
            render(TrackTimelineRows, {
                props: {
                    ...defaultProps,
                    showFrameTags: false,
                    onHideFrameTags: vi.fn(),
                    frameTags: [{ tag_id: 'tag-1', name: 'occluded', seq_numbers: [2] }]
                }
            });

            expect(screen.queryByTitle('occluded · Frame 3')).toBeNull();
        });

        describe('with many frame tags', () => {
            const frameTags = Array.from({ length: 5 }, (_, index) => ({
                tag_id: `tag-${index + 1}`,
                name: `tag ${index + 1}`,
                seq_numbers: [index % 4]
            }));
            const props = {
                ...defaultProps,
                sequenceId: 'sequence-1',
                showFrameTags: true,
                onHideFrameTags: vi.fn(),
                frameTags
            };
            const newTag = { tag_id: 'tag-6', name: 'tag 6', seq_numbers: [0] };
            const tagRowNames = () =>
                screen.getAllByTestId('tag-row-label').map((label) => label.textContent?.trim());

            it('lists the first three tags and says how many are shown', () => {
                localStorage.clear();
                render(TrackTimelineRows, { props });

                expect(tagRowNames()).toEqual(['tag 1', 'tag 2', 'tag 3']);
                expect(screen.getByText(/Showing 3 of 5 tags/)).toBeTruthy();
            });

            it('shows only the stored tags for this sequence', () => {
                localStorage.setItem(
                    'lightlyStudio_frameTimelineVisibleTags_sequence-1',
                    JSON.stringify(['tag-5'])
                );
                render(TrackTimelineRows, { props });

                expect(tagRowNames()).toEqual(['tag 5']);
                expect(screen.getByText(/Showing 1 of 5 tags/)).toBeTruthy();
                localStorage.clear();
            });

            it('keeps the first three tags listed when a tag is created', async () => {
                localStorage.clear();
                const { rerender } = render(TrackTimelineRows, { props });

                await rerender({ ...props, frameTags: [...frameTags, newTag] });

                expect(tagRowNames()).toEqual(['tag 1', 'tag 2', 'tag 3']);
                expect(screen.getByText(/Showing 3 of 6 tags/)).toBeTruthy();
            });

            it('adds a newly created tag to a stored choice', async () => {
                localStorage.setItem(
                    'lightlyStudio_frameTimelineVisibleTags_sequence-1',
                    JSON.stringify(['tag-5'])
                );
                const { rerender } = render(TrackTimelineRows, { props });

                await rerender({ ...props, frameTags: [...frameTags, newTag] });

                expect(tagRowNames()).toEqual(['tag 5', 'tag 6']);
                localStorage.clear();
            });

            it('hides the tag picker while frame tags are not shown', () => {
                render(TrackTimelineRows, { props: { ...props, showFrameTags: false } });

                expect(screen.queryByTestId('tag-visibility-select')).toBeNull();
            });
        });
    });
});

describe('TrackTimelineRows track quality warnings', () => {
    const speedSpike: TrackQualityWarningView = {
        rule: 'speed_spike',
        seq_number: 3,
        end_seq_number: 3,
        value: 9
    };
    const gap: TrackQualityWarningView = {
        rule: 'gap',
        seq_number: 1,
        end_seq_number: 2,
        value: 2
    };
    const quality = (warnings: TrackQualityWarningView[]): TrackQualityView => ({
        object_track_id: 'track-1',
        annotation_source_id: 'source',
        in_world_frame: true,
        values: [],
        warnings
    });

    it('marks a warning at its tick with the rule and the frame', () => {
        render(TrackTimelineRows, {
            props: { ...defaultProps, trackWarnings: [quality([speedSpike])] }
        });

        const markers = screen.getAllByTitle('Track quality warning: speed jump, frame 4');
        expect(markers).toHaveLength(1);
        expect(markers[0]?.tagName).toBe('BUTTON');
    });

    it('draws a gap as a button spanning its ticks, not a marker', () => {
        render(TrackTimelineRows, { props: { ...defaultProps, trackWarnings: [quality([gap])] } });

        const button = screen.getByRole('button', { name: 'Track quality warning: gap, frame 2' });
        expect(button.textContent?.trim()).toBe('');
        expect(button.style.left).toBe('25%');
        expect(button.style.width).toBe('50%');
    });

    it('reports a clicked gap without selecting a track position', async () => {
        const onSelectWarning = vi.fn();
        const onSelectTick = vi.fn();
        const onSelectAnnotation = vi.fn();
        render(TrackTimelineRows, {
            props: {
                ...defaultProps,
                onSelectTick,
                onSelectAnnotation,
                onSelectWarning,
                trackWarnings: [quality([gap])]
            }
        });

        await fireEvent.click(
            screen.getByRole('button', { name: 'Track quality warning: gap, frame 2' })
        );

        expect(onSelectWarning).toHaveBeenCalledWith(track, gap);
        expect(onSelectTick).not.toHaveBeenCalled();
        expect(onSelectAnnotation).not.toHaveBeenCalled();
    });

    it('shows no marker without track warnings', () => {
        render(TrackTimelineRows, { props: defaultProps });

        expect(screen.queryByTitle(/Track quality warning/)).toBeNull();
    });

    it('ignores warnings of another track or annotation source', () => {
        render(TrackTimelineRows, {
            props: {
                ...defaultProps,
                trackWarnings: [
                    { ...quality([speedSpike]), object_track_id: 'other' },
                    { ...quality([speedSpike]), annotation_source_id: 'other' }
                ]
            }
        });

        expect(screen.queryByTitle(/Track quality warning/)).toBeNull();
    });

    it('reports the clicked warning', async () => {
        const onSelectWarning = vi.fn();
        const onSelectTick = vi.fn();
        render(TrackTimelineRows, {
            props: {
                ...defaultProps,
                onSelectTick,
                onSelectWarning,
                trackWarnings: [quality([speedSpike])]
            }
        });

        await fireEvent.click(screen.getByTitle('Track quality warning: speed jump, frame 4'));

        expect(onSelectWarning).toHaveBeenCalledWith(track, speedSpike);
        expect(onSelectTick).not.toHaveBeenCalled();
    });
});
