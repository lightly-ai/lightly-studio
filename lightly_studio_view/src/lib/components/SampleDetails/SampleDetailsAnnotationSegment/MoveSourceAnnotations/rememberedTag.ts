// The tag stays picked from image to image, so reviewing many images needs one click each.
// It is kept until the page reloads.
const rememberedTagIds = new Map<string, string>();

export const getRememberedTagId = (collectionId: string): string | undefined =>
    rememberedTagIds.get(collectionId);

export const rememberTagId = (collectionId: string, tagId: string | undefined): void => {
    if (tagId === undefined) {
        rememberedTagIds.delete(collectionId);
        return;
    }
    rememberedTagIds.set(collectionId, tagId);
};
