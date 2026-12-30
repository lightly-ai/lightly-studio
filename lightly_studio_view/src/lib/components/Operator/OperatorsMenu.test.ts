import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { ApiError } from '#lib/api/ApiError.ts';
import {
    getOperators,
    type RegisteredOperatorMetadata
} from '#lib/api/lightly_studio_local/index.ts';
import { useOperatorsDialog } from '#lib/hooks/index.ts';
import { APP_ROUTES } from '#lib/routes.ts';
import OperatorsMenu from './OperatorsMenu.svelte';

type GetOperatorsResponse = Awaited<ReturnType<typeof getOperators>>;

const { page } = vi.hoisted(() => ({
    page: {
        route: { id: '' as string | null },
        params: { collection_id: 'images-1', collection_type: 'image' },
        data: { collection: { parent_collection_id: null as string | null } }
    }
}));

vi.mock('$app/state', () => ({ page }));
vi.mock('@tanstack/svelte-query', () => ({
    useQueryClient: () => ({ invalidateQueries: vi.fn() })
}));
vi.mock('#lib/api/lightly_studio_local/index.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/api/lightly_studio_local/index.ts')>()),
    getOperators: vi.fn(),
    getOperatorParameters: vi.fn().mockResolvedValue({ data: [] })
}));
vi.mock('#lib/hooks/usePostHog.ts', () => ({ usePostHog: () => ({ trackEvent: vi.fn() }) }));

const imagePlugin: RegisteredOperatorMetadata = {
    operator_id: 'image-plugin',
    name: 'Tag images',
    supported_scopes: ['image']
};
const videoPlugin: RegisteredOperatorMetadata = {
    operator_id: 'video-plugin',
    name: 'Cut videos',
    supported_scopes: ['video']
};
const rootPlugin: RegisteredOperatorMetadata = {
    operator_id: 'root-plugin',
    name: 'Import dataset',
    supported_scopes: ['root']
};

const { openOperatorsDialog, closeOperatorsDialog } = useOperatorsDialog();

const renderMenu = (response: Partial<GetOperatorsResponse>) => {
    vi.mocked(getOperators).mockResolvedValue(response as GetOperatorsResponse);
    render(OperatorsMenu);
};

describe('OperatorsMenu', () => {
    beforeEach(() => {
        page.route.id = APP_ROUTES.images;
        page.data.collection.parent_collection_id = null;
        openOperatorsDialog();
    });

    afterEach(() => closeOperatorsDialog());

    it('shows that the plugins are loading', async () => {
        vi.mocked(getOperators).mockReturnValue(new Promise(() => {}) as never);
        render(OperatorsMenu);

        expect(await screen.findByText('Loading plugins…')).toBeInTheDocument();
    });

    it('shows the error when the plugins do not load', async () => {
        renderMenu({ error: new ApiError('Refused.', 403) as never });

        expect(await screen.findByText('Refused.')).toBeInTheDocument();
        expect(screen.queryByText('No plugins available.')).not.toBeInTheDocument();
    });

    it('says when no plugins are installed', async () => {
        renderMenu({ data: [] });

        expect(await screen.findByText('No plugins available.')).toBeInTheDocument();
    });

    it('offers only the plugins that apply to the current view', async () => {
        renderMenu({ data: [imagePlugin, videoPlugin] });

        expect(await screen.findByRole('button', { name: 'Tag images' })).toBeInTheDocument();
        expect(screen.getByText('Not applicable in current view')).toBeInTheDocument();
        expect(screen.getByText('Cut videos')).toBeInTheDocument();
        expect(screen.queryByRole('button', { name: 'Cut videos' })).not.toBeInTheDocument();
    });

    it('offers dataset plugins on the root collection', async () => {
        renderMenu({ data: [rootPlugin] });

        expect(await screen.findByRole('button', { name: 'Import dataset' })).toBeInTheDocument();
    });

    it('does not offer dataset plugins on a child collection', async () => {
        page.data.collection.parent_collection_id = 'root-1';
        renderMenu({ data: [rootPlugin] });

        expect(await screen.findByText('Import dataset')).toBeInTheDocument();
        expect(screen.queryByRole('button', { name: 'Import dataset' })).not.toBeInTheDocument();
    });

    it('replaces the menu with the dialog of the selected plugin', async () => {
        renderMenu({ data: [imagePlugin] });

        await userEvent.click(await screen.findByRole('button', { name: 'Tag images' }));

        expect(await screen.findByRole('heading', { name: 'Tag images' })).toBeInTheDocument();
        await waitFor(() =>
            expect(screen.queryByText('Select a plugin to launch.')).not.toBeInTheDocument()
        );
    });

    it('closes the dialog of the selected plugin', async () => {
        renderMenu({ data: [imagePlugin] });
        await userEvent.click(await screen.findByRole('button', { name: 'Tag images' }));

        await userEvent.click(await screen.findByRole('button', { name: 'Cancel' }));

        await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    });
});
