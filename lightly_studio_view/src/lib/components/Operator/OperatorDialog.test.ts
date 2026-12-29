import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { APP_ROUTES } from '#lib/routes.ts';
import { useVideoFramesBounds } from '#lib/hooks/index.ts';
import { ApiError } from '#lib/api/ApiError.ts';
import {
    executeOperator,
    getOperatorParameters,
    type ParameterView
} from '#lib/api/lightly_studio_local/index.ts';
import OperatorDialog from './OperatorDialog.svelte';

const { page } = await vi.hoisted(async () => {
    const { writable } = await import('svelte/store');
    return {
        page: writable<{ route: { id: string | null }; params: Record<string, string> }>({
            route: { id: '' },
            params: {}
        })
    };
});

vi.mock('$app/state', async () => {
    const { fromStore } = await import('svelte/store');
    const current = fromStore(page);
    return {
        page: {
            get route() {
                return current.current.route;
            },
            get params() {
                return current.current.params;
            }
        }
    };
});
vi.mock('@tanstack/svelte-query', () => ({
    useQueryClient: () => ({ invalidateQueries: vi.fn() })
}));
vi.mock('#lib/api/lightly_studio_local/index.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/api/lightly_studio_local/index.ts')>()),
    readTags: vi.fn().mockResolvedValue({ data: [] }),
    getOperatorParameters: vi.fn(),
    executeOperator: vi.fn()
}));
vi.mock('#lib/hooks/usePostHog.ts', () => ({ usePostHog: () => ({ trackEvent: vi.fn() }) }));

const setPage = (routeId: string | null, collectionType: string, collectionId: string) =>
    page.set({
        route: { id: routeId },
        params: {
            dataset_id: 'dataset-1',
            collection_type: collectionType,
            collection_id: collectionId
        }
    });

const defaultProps = {
    operatorMetadata: { operator_id: 'operator-1', name: 'Test operator' },
    isOpen: true,
    onOpenChange: vi.fn()
};

describe('OperatorDialog', () => {
    beforeEach(() => {
        vi.mocked(getOperatorParameters).mockResolvedValue({ data: [] } as unknown as Awaited<
            ReturnType<typeof getOperatorParameters>
        >);
    });

    it('follows the filters of the current page after navigation', async () => {
        const frames = useVideoFramesBounds();
        frames.updateVideoFramesBounds({ frame_number: { min: 0, max: 100 } });
        frames.updateVideoFramesBoundsValues({ frame_number: { min: 0, max: 100 } });
        setPage(APP_ROUTES.videos, 'video', 'videos-1');

        render(OperatorDialog, { props: { ...defaultProps, operatorMetadata: null } });
        expect(await screen.findByText('all 0 videos')).toBeInTheDocument();

        setPage(APP_ROUTES.frames, 'video_frame', 'frames-1');
        frames.updateVideoFramesBoundsValues({ frame_number: { min: 10, max: 100 } });

        await waitFor(() =>
            expect(screen.getByText('0 filtered video frames')).toBeInTheDocument()
        );
    });

    describe('execution', () => {
        const executeWith = async (response: Awaited<ReturnType<typeof executeOperator>>) => {
            vi.mocked(executeOperator).mockResolvedValue(response);
            setPage(APP_ROUTES.images, 'image', 'images-1');
            render(OperatorDialog, { props: defaultProps });
            await userEvent.click(await screen.findByRole('button', { name: 'Execute' }));
        };

        it('shows the message of a successful run', async () => {
            await executeWith({
                data: { success: true, message: 'Tagged 3 images.' }
            } as Awaited<ReturnType<typeof executeOperator>>);

            expect(await screen.findByText('Tagged 3 images.')).toBeInTheDocument();
            expect(executeOperator).toHaveBeenCalledWith(
                expect.objectContaining({
                    path: { operator_id: 'operator-1' },
                    body: expect.objectContaining({
                        context: expect.objectContaining({ collection_id: 'images-1' })
                    })
                })
            );
        });

        it('shows the message of a failed run', async () => {
            await executeWith({
                data: { success: false, message: 'No images to tag.' }
            } as Awaited<ReturnType<typeof executeOperator>>);

            expect(await screen.findByText('Error: No images to tag.')).toBeInTheDocument();
        });

        it('shows the error that the server returns', async () => {
            await executeWith({ error: new ApiError('Refused.', 403) } as unknown as Awaited<
                ReturnType<typeof executeOperator>
            >);

            expect(await screen.findByText('Error: Refused.')).toBeInTheDocument();
        });

        it('shows an error when the server returns no result', async () => {
            await executeWith({ data: undefined } as Awaited<ReturnType<typeof executeOperator>>);

            expect(
                await screen.findByText('Error: Operator execution returned no result.')
            ).toBeInTheDocument();
        });
    });

    describe('parameters', () => {
        const promptParameter: ParameterView = {
            name: 'prompt',
            description: 'What to find',
            default: 'person',
            required: true,
            param_type: 'string'
        };
        const overwriteParameter: ParameterView = {
            name: 'overwrite',
            description: 'Replace existing annotations',
            default: false,
            required: false,
            param_type: 'bool'
        };

        const renderWithParameters = (
            response: Partial<Awaited<ReturnType<typeof getOperatorParameters>>>
        ) => {
            vi.mocked(getOperatorParameters).mockResolvedValue(
                response as Awaited<ReturnType<typeof getOperatorParameters>>
            );
            setPage(APP_ROUTES.images, 'image', 'images-1');
            return render(OperatorDialog, { props: defaultProps });
        };

        it('runs the plugin with the values that the user enters', async () => {
            vi.mocked(executeOperator).mockResolvedValue({
                data: { success: true, message: 'Done.' }
            } as Awaited<ReturnType<typeof executeOperator>>);
            renderWithParameters({ data: [promptParameter, overwriteParameter] });

            const promptInput = await screen.findByLabelText(/prompt/);
            await userEvent.clear(promptInput);
            expect(screen.getByRole('button', { name: 'Execute' })).toBeDisabled();
            await userEvent.type(promptInput, 'car');
            await userEvent.click(screen.getByRole('checkbox', { name: /overwrite/ }));
            await userEvent.click(screen.getByRole('button', { name: 'Execute' }));

            expect(await screen.findByText('Done.')).toBeInTheDocument();
            expect(executeOperator).toHaveBeenLastCalledWith(
                expect.objectContaining({
                    body: expect.objectContaining({
                        parameters: { prompt: 'car', overwrite: true }
                    })
                })
            );
        });

        it('shows the error when the parameters do not load', async () => {
            renderWithParameters({ error: new ApiError('Refused.', 403) as never });

            expect(await screen.findByText('Refused.')).toBeInTheDocument();
            expect(screen.queryByRole('button', { name: 'Execute' })).not.toBeInTheDocument();
        });

        it('forgets the entered values and the last error when it closes', async () => {
            vi.mocked(executeOperator).mockResolvedValue({
                data: { success: false, message: 'No images to tag.' }
            } as Awaited<ReturnType<typeof executeOperator>>);
            const { rerender } = renderWithParameters({ data: [promptParameter] });
            await userEvent.type(await screen.findByLabelText(/prompt/), ' on a bike');
            await userEvent.click(screen.getByRole('button', { name: 'Execute' }));
            await screen.findByText('Error: No images to tag.');

            await rerender({ isOpen: false });
            await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
            await rerender({ isOpen: true });

            expect(await screen.findByLabelText(/prompt/)).toHaveValue('person');
            expect(screen.queryByText('Error: No images to tag.')).not.toBeInTheDocument();
        });
    });
});
