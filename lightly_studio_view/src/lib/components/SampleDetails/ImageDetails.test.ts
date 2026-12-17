import { fireEvent, render, screen } from '@testing-library/svelte';
import { createRawSnippet } from 'svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { SlotRegistry } from '$lib/extensions';
import type { Collection } from '$lib/services/types';
import { registry } from '$lib/extensions/registry';
import FakeSlotItem from '$lib/extensions/ExtensionSlot/FakeSlotItem.test.svelte';
import FakeSlotWrapper, {
    resetFakeSlotWrapper,
    setFakeSlotWrapper
} from '$lib/extensions/ExtensionSlot/FakeSlotWrapper.test.svelte';
import { workflowFile } from '$lib/components/Workflow/workflowFile.fixture';
import ImageDetails from './ImageDetails.svelte';

const SAMPLE_URL = 'http://localhost/datasets/dataset-1/images/collection-1/images/sample-1';
const BATCH_QUERY = '?workflow_project=project-1&workflow_batch=batch-1';

const { gotoMock, pageState } = vi.hoisted(() => ({
    gotoMock: vi.fn(),
    pageState: {
        url: new URL('http://localhost/'),
        state: {} as App.PageState
    }
}));

vi.mock('$lib/extensions/registry', () => ({ registry: {} as SlotRegistry }));
vi.mock('$app/navigation', () => ({ goto: gotoMock, preloadData: vi.fn() }));
vi.mock('$app/state', () => ({
    page: {
        get url() {
            return pageState.url;
        },
        get state() {
            return pageState.state;
        },
        params: {
            dataset_id: 'dataset-1',
            collection_type: 'images',
            collection_id: 'collection-1',
            sampleId: 'sample-1'
        }
    }
}));
vi.mock('./SampleDetailsPanel.svelte', async () => ({
    default: (await import('./ImageDetailsPanel.stub.svelte')).default
}));
vi.mock('$lib/hooks/useImage/useImage', () => ({
    useImage: () => ({
        image: {
            data: { sample: { sample_id: 'sample-1' }, width: 1, height: 1, annotations: [] }
        },
        refetch: vi.fn()
    })
}));
vi.mock('$lib/hooks/useAdjacentImages/useAdjacentImages', () => ({
    useAdjacentImages: () => ({
        query: { data: { previous_sample_id: 'sample-0', next_sample_id: 'sample-2' } }
    })
}));
vi.mock('$lib/contexts/SampleDetailsAnnotation.svelte', () => ({
    useAnnotationLabelContext: () => ({ context: { isDrawing: false } })
}));
vi.mock('$lib/hooks/useAuth/useAuth', () => ({
    default: () => ({ user: { role: 'editor' } })
}));
vi.mock('$lib/hooks', () => ({
    useWorkflowFile: (getParams: () => unknown) => ({
        query: { data: getParams() ? workflowFile : undefined, isError: false }
    }),
    useWorkflowFileTransition: () => ({ mutation: { mutateAsync: vi.fn(), isPending: false } })
}));

const defaultProps = {
    sampleId: 'sample-1',
    collection: { collection_id: 'collection-1' } as Collection,
    children: createRawSnippet(() => ({ render: () => '<div></div>' }))
};

beforeEach(() => {
    pageState.url = new URL(SAMPLE_URL);
    pageState.state = {};
});

describe('ImageDetails breadcrumb', () => {
    it('shows the batch path when opened from a batch link', () => {
        pageState.url = new URL(`${SAMPLE_URL}${BATCH_QUERY}`);
        render(ImageDetails, { props: defaultProps });

        const breadcrumb = screen.getByTestId('workflow-breadcrumb');
        expect(breadcrumb).toHaveTextContent('Roads');
        expect(breadcrumb).toHaveTextContent('Batch 1');
        expect(screen.queryByTestId('sample-details-breadcrumb')).not.toBeInTheDocument();
    });

    it('shows the dataset path when a batched sample is opened from the grid', () => {
        pageState.url = new URL(`${SAMPLE_URL}${BATCH_QUERY}`);
        pageState.state = { nav: 'dataset' };
        render(ImageDetails, { props: defaultProps });

        const breadcrumb = screen.getByTestId('sample-details-breadcrumb');
        expect(breadcrumb).toHaveTextContent('Root');
        expect(breadcrumb).toHaveTextContent('Samples');
        expect(screen.queryByTestId('workflow-breadcrumb')).not.toBeInTheDocument();
    });

    it('shows the dataset path outside a batch', () => {
        render(ImageDetails, { props: defaultProps });

        expect(screen.getByTestId('sample-details-breadcrumb')).toBeInTheDocument();
        expect(screen.queryByTestId('workflow-breadcrumb')).not.toBeInTheDocument();
    });
});

describe('ImageDetails extension slots', () => {
    beforeEach(() => {
        delete registry['sample.details.breadcrumb'];
        delete registry['sample.details.navigation'];
        delete registry['sample.details.side-panel'];
        delete registry['sample.details.notice'];
        resetFakeSlotWrapper();
        gotoMock.mockReset();
    });

    it('renders the breadcrumb and both arrows when nothing is registered', () => {
        render(ImageDetails, { props: defaultProps });

        expect(screen.getByTestId('sample-details-breadcrumb')).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Previous sample' })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Next sample' })).toBeInTheDocument();
    });

    it('lets a registered breadcrumb component replace the breadcrumb', () => {
        registry['sample.details.breadcrumb'] = FakeSlotWrapper;
        setFakeSlotWrapper({ rendersFallback: false });
        render(ImageDetails, { props: defaultProps });

        expect(screen.getByTestId('fake-slot-wrapper')).toHaveTextContent('sample-1');
        expect(screen.queryByTestId('sample-details-breadcrumb')).not.toBeInTheDocument();
    });

    it('renders the components registered in the side panel slot', () => {
        registry['sample.details.side-panel'] = [FakeSlotItem];
        render(ImageDetails, { props: defaultProps });

        expect(screen.getByTestId('fake-slot-item')).toHaveTextContent('sample-1');
    });

    it('renders the components registered in the notice slot', () => {
        registry['sample.details.notice'] = [FakeSlotItem];
        render(ImageDetails, { props: defaultProps });

        expect(screen.getByTestId('fake-slot-item')).toHaveTextContent('sample-1');
    });

    it('mounts the notice again for another sample', async () => {
        registry['sample.details.notice'] = [FakeSlotItem];
        const { rerender } = render(ImageDetails, { props: defaultProps });
        const firstNotice = screen.getByTestId('fake-slot-item');

        await rerender({ ...defaultProps, sampleId: 'sample-2' });

        const secondNotice = screen.getByTestId('fake-slot-item');
        expect(secondNotice).toHaveTextContent('sample-2');
        expect(secondNotice).not.toBe(firstNotice);
    });

    it('sends previous and next to the hrefs of a registered navigation component', async () => {
        registry['sample.details.navigation'] = FakeSlotWrapper;
        setFakeSlotWrapper({ hrefs: { previousHref: null, nextHref: '/other-next' } });
        render(ImageDetails, { props: defaultProps });

        await fireEvent.click(screen.getByRole('button', { name: 'Next sample' }));

        expect(gotoMock).toHaveBeenCalledExactlyOnceWith('/other-next');
        expect(screen.getByTestId('fake-slot-wrapper')).toHaveAttribute(
            'data-target-href',
            '/datasets/dataset-1/images/collection-1/images/target-sample'
        );
        expect(screen.queryByRole('button', { name: 'Previous sample' })).not.toBeInTheDocument();
    });
});
