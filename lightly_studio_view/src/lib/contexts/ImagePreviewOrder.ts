import { getContext, setContext } from 'svelte';
import { fromStore, writable } from 'svelte/store';

const key = Symbol('image preview order');

export class ImagePreviewOrder {
    readonly preview = writable<{ collectionId: string; ids: string[] } | undefined>();
    private readonly active = fromStore(this.preview);

    idsFor(collectionId: string) {
        const preview = this.active.current;
        return preview && preview.collectionId === collectionId ? preview.ids : undefined;
    }
}

export function provideImagePreviewOrder() {
    return setContext(key, new ImagePreviewOrder());
}

export function getImagePreviewOrder() {
    return getContext<ImagePreviewOrder | undefined>(key);
}
