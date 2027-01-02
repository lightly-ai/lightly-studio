import type { Page } from '$app/state';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/svelte';
import NavigationMenu from './NavigationMenu.svelte';
import { SampleType, type CollectionView } from '#lib/api/lightly_studio_local/index.ts';
import '@testing-library/jest-dom';
import * as useAuthModule from '#lib/hooks/useAuth/useAuth.ts';
import * as useGlobalStorageModule from '#lib/hooks/useGlobalStorage.ts';
import * as appState from '$app/state';
import type { SlotRegistry } from '#lib/extensions/index.ts';
import { registry } from '#lib/extensions/registry.ts';
import FakeCollectionWrapper from './FakeCollectionWrapper.test.svelte';

vi.mock('#lib/hooks/useAuth/useAuth.ts');
vi.mock('#lib/hooks/useGlobalStorage.ts');
vi.mock('#lib/extensions/registry.ts', () => ({ registry: {} as SlotRegistry }));

describe('NavigationMenu', () => {
    const mockSetCollection = vi.fn();

    const mockCollection: CollectionView = {
        collection_id: 'test-collection',
        name: 'Test Collection',
        sample_type: SampleType.IMAGE,
        created_at: new Date('2023-01-01'),
        updated_at: new Date('2023-01-02')
    };

    const setup = (userState: { user?: { role: string; email: string } | null } = {}) => {
        const app = appState;
        vi.spyOn(app, 'page', 'get').mockReturnValue({
            route: {
                id: null,
                uid: null,
                pattern: '/datasets/[dataset_id]/[collection_type]/[collection_id]/images'
            },
            params: {
                dataset_id: 'test-dataset-id',
                collection_type: 'image',
                collection_id: 'test-collection'
            }
        } as unknown as Page<Record<string, string>, string | null>);

        vi.mocked(useAuthModule.default).mockReturnValue({
            token: userState.user ? 'test-token' : undefined,
            isAuthenticated: !!userState.user,
            user: userState.user
        });

        vi.mocked(useGlobalStorageModule.useGlobalStorage).mockReturnValue({
            setCollection: mockSetCollection
        } as unknown);
    };

    beforeEach(() => {
        vi.clearAllMocks();
        for (const name of Object.keys(registry) as (keyof SlotRegistry)[]) {
            delete registry[name];
        }
    });

    describe('Menu items based on user authentication', () => {
        it('should not render Datasets menu item when user is not authenticated', () => {
            setup({ user: null });

            render(NavigationMenu, { props: { collection: mockCollection } });

            expect(screen.queryByText('Datasets')).not.toBeInTheDocument();
        });

        it('should render Datasets menu item when user is authenticated', () => {
            setup({
                user: {
                    role: 'viewer',
                    email: 'viewer@example.com'
                }
            });

            render(NavigationMenu, { props: { collection: mockCollection } });

            expect(screen.getByText('Datasets')).toBeInTheDocument();
        });

        it('should render only Datasets for authenticated users', () => {
            setup({
                user: {
                    role: 'viewer',
                    email: 'viewer@example.com'
                }
            });

            render(NavigationMenu, { props: { collection: mockCollection } });

            expect(screen.getByText('Datasets')).toBeInTheDocument();
        });
    });

    describe('Sample type menu items', () => {
        it('should render Images menu item for IMAGE sample type', () => {
            setup({ user: null });

            render(NavigationMenu, { props: { collection: mockCollection } });

            expect(screen.getByText('Images')).toBeInTheDocument();
        });

        it('should render Videos menu item for VIDEO sample type', () => {
            setup({ user: null });

            const videoCollection: CollectionView = {
                ...mockCollection,
                sample_type: SampleType.VIDEO
            };

            render(NavigationMenu, { props: { collection: videoCollection } });

            expect(screen.getByText('Videos')).toBeInTheDocument();
        });

        it('should render Frames menu item for VIDEO_FRAME sample type', () => {
            setup({ user: null });

            const frameCollection: CollectionView = {
                ...mockCollection,
                sample_type: SampleType.VIDEO_FRAME
            };

            render(NavigationMenu, { props: { collection: frameCollection } });

            expect(screen.getByText('Frames')).toBeInTheDocument();
        });

        it('should render Annotations menu item for ANNOTATION sample type', () => {
            setup({ user: null });

            const annotationCollection: CollectionView = {
                ...mockCollection,
                sample_type: SampleType.ANNOTATION
            };

            render(NavigationMenu, { props: { collection: annotationCollection } });

            expect(screen.getByText('Annotations')).toBeInTheDocument();
        });

        it('should render Captions menu item for CAPTION sample type', () => {
            setup({ user: null });

            const captionCollection: CollectionView = {
                ...mockCollection,
                sample_type: SampleType.CAPTION
            };

            render(NavigationMenu, { props: { collection: captionCollection } });

            expect(screen.getByText('Captions')).toBeInTheDocument();
        });
    });

    describe('Menu items with nested collections', () => {
        it('should render child collection menu items', () => {
            setup({ user: null });

            const collectionWithChildren: CollectionView = {
                ...mockCollection,
                children: [
                    {
                        collection_id: 'child-1',
                        name: 'Child Collection',
                        sample_type: SampleType.VIDEO,
                        created_at: new Date(),
                        updated_at: new Date()
                    }
                ]
            };

            render(NavigationMenu, { props: { collection: collectionWithChildren } });

            expect(screen.getByText('Images')).toBeInTheDocument();
            expect(screen.getByText('Videos')).toBeInTheDocument();
        });

        it('should render all menu items including authentication-dependent ones with children', () => {
            setup({
                user: {
                    role: 'admin',
                    email: 'admin@example.com'
                }
            });

            const collectionWithChildren: CollectionView = {
                ...mockCollection,
                children: [
                    {
                        collection_id: 'child-1',
                        name: 'Child Collection',
                        sample_type: SampleType.VIDEO,
                        created_at: new Date(),
                        updated_at: new Date()
                    }
                ]
            };

            render(NavigationMenu, { props: { collection: collectionWithChildren } });

            expect(screen.getByText('Datasets')).toBeInTheDocument();
            expect(screen.getByText('Images')).toBeInTheDocument();
            expect(screen.getByText('Videos')).toBeInTheDocument();
        });
    });

    describe('Collection item extension slot', () => {
        it('renders the collection item when nothing is registered', () => {
            setup({ user: null });

            render(NavigationMenu, { props: { collection: mockCollection } });

            expect(screen.getByText('Images')).toBeInTheDocument();
            expect(screen.queryByTestId('fake-collection-wrapper')).not.toBeInTheDocument();
        });

        it('passes the collection id to the registered wrapper and renders its fallback', () => {
            setup({ user: null });
            registry['nav.collection'] = FakeCollectionWrapper;

            render(NavigationMenu, { props: { collection: mockCollection } });

            const wrapper = screen.getByTestId('fake-collection-wrapper');
            expect(wrapper).toHaveAttribute('data-collection-id', 'test-collection');
            expect(screen.getByTestId('navigation-menu-images')).toHaveTextContent('Custom');
        });

        it('does not wrap a child item when the root collection has no view', () => {
            setup({ user: null });
            registry['nav.collection'] = FakeCollectionWrapper;
            const rootWithoutView: CollectionView = {
                ...mockCollection,
                sample_type: SampleType.MCAP,
                children: [{ ...mockCollection, collection_id: 'child-1' }]
            };

            render(NavigationMenu, { props: { collection: rootWithoutView } });

            expect(screen.getByText('Images')).toBeInTheDocument();
            expect(screen.queryByTestId('fake-collection-wrapper')).not.toBeInTheDocument();
        });
    });
});
