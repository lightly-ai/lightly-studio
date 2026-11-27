import { render, screen, waitFor } from '@testing-library/svelte';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { workflowFile } from '$lib/components/Workflow/workflowFile.fixture';
import { STALE_FILE_MESSAGE } from '$lib/hooks/useWorkflowFile/useWorkflowFile.svelte';
import type { createWorkflowFileContext } from './WorkflowFile.svelte';
import WorkflowFileContextTestWrapper from './WorkflowFileContextTestWrapper.test.svelte';

type Context = ReturnType<typeof createWorkflowFileContext>;

const json = (body: unknown, status = 200) =>
    Promise.resolve(new Response(JSON.stringify(body), { status }));

/** Renders the context for a batch file and waits until it shows the expected state. */
const renderLoadedContext = async (loadedState = 'in_progress') => {
    let context: Context | undefined;
    render(WorkflowFileContextTestWrapper, {
        props: { onContext: (value) => (context = value) }
    });
    await waitFor(() => expect(screen.getByTestId('probe-state')).toHaveTextContent(loadedState));
    return context!;
};

describe('createWorkflowFileContext', () => {
    afterEach(() => {
        vi.unstubAllGlobals();
    });

    it('shows the new state only after the service confirmed the move', async () => {
        let state = workflowFile.state;
        let confirm: (response: Response) => void = () => {};
        vi.stubGlobal(
            'fetch',
            vi.fn((url: string) => {
                if (url.endsWith('/transitions')) {
                    return new Promise<Response>((resolve) => {
                        confirm = (response) => {
                            state = 'in_review';
                            resolve(response);
                        };
                    });
                }
                return json({ ...workflowFile, state });
            })
        );
        const context = await renderLoadedContext();

        const transition = context.transition('in_review');
        await waitFor(() => expect(context.transitioning).toBe(true));
        expect(screen.getByTestId('probe-state')).toHaveTextContent('in_progress');

        confirm(new Response('{}'));
        await transition;

        expect(screen.getByTestId('probe-state')).toHaveTextContent('in_review');
        await waitFor(() => expect(context.transitioning).toBe(false));
    });

    it('says the file changed and shows it as the service has it, read-only', async () => {
        let state = workflowFile.state;
        vi.stubGlobal(
            'fetch',
            vi.fn((url: string) => {
                if (url.endsWith('/transitions')) {
                    // Another tab submitted the file first.
                    state = 'in_review';
                    return json({ detail: 'Cannot move a file from In review to In review' }, 409);
                }
                const turn = state !== 'in_review';
                return json({ ...workflowFile, state, can_edit: turn, your_turn: turn });
            })
        );
        const context = await renderLoadedContext();

        await expect(context.transition('in_review')).rejects.toThrow(STALE_FILE_MESSAGE);
        expect(screen.getByTestId('probe-state')).toHaveTextContent('in_review');
        expect(context.canEdit).toBe(false);
        expect(context.locked).toBe(true);
    });

    describe('next sample', () => {
        it('opens the next sample the page registered', async () => {
            vi.stubGlobal(
                'fetch',
                vi.fn(() => json(workflowFile))
            );
            const context = await renderLoadedContext();
            const first = vi.fn();
            const second = vi.fn();

            const unregisterFirst = context.registerNext(first);
            context.registerNext(second);
            // A stepper that unmounts after its successor registered leaves the successor in place.
            unregisterFirst();
            context.goToNext();

            expect(first).not.toHaveBeenCalled();
            expect(second).toHaveBeenCalledOnce();
        });

        it('stays on the sample when there is no next sample', async () => {
            vi.stubGlobal(
                'fetch',
                vi.fn(() => json(workflowFile))
            );
            const context = await renderLoadedContext();
            const next = vi.fn();

            context.registerNext(next)();

            expect(() => context.goToNext()).not.toThrow();
            expect(next).not.toHaveBeenCalled();
        });
    });

    it('fails when the moved file cannot be read again', async () => {
        let moved = false;
        vi.stubGlobal(
            'fetch',
            vi.fn((url: string) => {
                if (url.endsWith('/transitions')) {
                    moved = true;
                    return json({});
                }
                return moved ? json({}, 500) : json(workflowFile);
            })
        );
        const context = await renderLoadedContext();

        await expect(context.transition('in_review')).rejects.toThrow(
            'Could not load the batch context (500)'
        );
    });

    describe('startWork', () => {
        /** Serves the file in `state` and records every move the context asks for. */
        const stubService = (file: typeof workflowFile) => {
            let state = file.state;
            const moves: string[] = [];
            vi.stubGlobal(
                'fetch',
                vi.fn((url: string, init?: RequestInit) => {
                    if (url.endsWith('/transitions')) {
                        state = JSON.parse(String(init?.body)).state;
                        moves.push(state);
                        return json({});
                    }
                    return json({ ...file, state });
                })
            );
            return moves;
        };

        it('moves a not-started file to in progress when its labeler annotates it', async () => {
            const moves = stubService({ ...workflowFile, state: 'not_started' });
            const context = await renderLoadedContext('not_started');

            await context.startWork(workflowFile.sample_id);

            expect(moves).toEqual(['in_progress']);
            expect(screen.getByTestId('probe-state')).toHaveTextContent('in_progress');
        });

        it.each([
            ['the file was already started', { state: 'in_progress' as const }],
            [
                'the reviewer annotates',
                { state: 'not_started' as const, your_role: 'reviewer' as const }
            ],
            [
                'it is not the user’s turn',
                { state: 'not_started' as const, can_edit: false, your_turn: false }
            ],
            [
                'an unassigned admin annotates',
                {
                    state: 'not_started' as const,
                    your_role: null,
                    can_edit: true,
                    your_turn: false
                }
            ],
            [
                'an admin labeler annotates out of turn',
                { state: 'not_started' as const, can_edit: true, your_turn: false }
            ]
        ])('does nothing when %s', async (_, change) => {
            const moves = stubService({ ...workflowFile, ...change });
            const context = await renderLoadedContext(change.state);

            await context.startWork(workflowFile.sample_id);

            expect(moves).toEqual([]);
        });

        it('does nothing for an annotation on another sample', async () => {
            const moves = stubService({ ...workflowFile, state: 'not_started' });
            const context = await renderLoadedContext('not_started');

            await context.startWork('another-sample');

            expect(moves).toEqual([]);
        });
    });
});

describe('recordActivity', () => {
    afterEach(() => {
        vi.unstubAllGlobals();
        vi.restoreAllMocks();
    });

    /** Serves the file and records the time of every heartbeat the context sends. */
    const stubService = (file: typeof workflowFile) => {
        const heartbeats: string[] = [];
        vi.stubGlobal(
            'fetch',
            vi.fn((url: string, init?: RequestInit) => {
                if (url.endsWith('/heartbeats')) {
                    expect(url).toBe('/workflow/projects/p1/batches/b1/files/s1/heartbeats');
                    heartbeats.push(JSON.parse(String(init?.body)).at);
                    return Promise.resolve(new Response(null, { status: 204 }));
                }
                return json(file);
            })
        );
        return heartbeats;
    };

    it('sends at most one heartbeat every 15 seconds while the file is editable', async () => {
        const heartbeats = stubService(workflowFile);
        const context = await renderLoadedContext();
        const start = Date.parse('2026-11-17T12:00:00Z');
        const now = vi.spyOn(Date, 'now');

        for (const seconds of [0, 5, 14.9, 15, 20, 31]) {
            now.mockReturnValue(start + seconds * 1000);
            context.recordActivity();
        }

        expect(heartbeats).toEqual([
            '2026-11-17T12:00:00.000Z',
            '2026-11-17T12:00:15.000Z',
            '2026-11-17T12:00:31.000Z'
        ]);
    });

    it('sends nothing while the user may not edit the file', async () => {
        const heartbeats = stubService({ ...workflowFile, can_edit: false });
        const context = await renderLoadedContext();

        context.recordActivity();

        expect(heartbeats).toEqual([]);
    });

    it('sends nothing for an admin editing a file that is not their turn', async () => {
        const heartbeats = stubService({ ...workflowFile, can_edit: true, your_turn: false });
        const context = await renderLoadedContext();

        context.recordActivity();

        expect(heartbeats).toEqual([]);
    });

    it('keeps working when a heartbeat is refused', async () => {
        const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
        vi.stubGlobal(
            'fetch',
            vi.fn((url: string) =>
                url.endsWith('/heartbeats') ? json({}, 403) : json(workflowFile)
            )
        );
        const context = await renderLoadedContext();

        expect(() => context.recordActivity()).not.toThrow();
        await waitFor(() =>
            expect(fetch).toHaveBeenCalledWith(
                expect.stringMatching(/\/heartbeats$/),
                expect.anything()
            )
        );
        expect(screen.getByTestId('probe-state')).toHaveTextContent('in_progress');
        await waitFor(() => expect(warn).toHaveBeenCalled());
    });
});
