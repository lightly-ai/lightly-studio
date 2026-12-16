import { getContext, setContext } from 'svelte';

const key = Symbol('image preview order');

export class ImagePreviewOrder {
    preview = $state.raw<{ collectionId: string; ids: string[] }>();

    idsFor(collectionId: string) {
        return this.preview?.collectionId === collectionId ? this.preview?.ids : undefined;
    }
}

export function provideImagePreviewOrder() {
    return setContext(key, new ImagePreviewOrder());
}

export function getImagePreviewOrder() {
    return getContext<ImagePreviewOrder | undefined>(key);
}
