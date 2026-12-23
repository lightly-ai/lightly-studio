import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { triggerDownloadBlob } from './triggerDownloadBlob';

describe('triggerDownloadBlob', () => {
    const createObjectURL = vi.fn(() => 'blob:download');
    const revokeObjectURL = vi.fn();

    beforeEach(() => {
        // jsdom does not implement object URLs.
        vi.stubGlobal(
            'URL',
            Object.assign(class extends URL {}, { createObjectURL, revokeObjectURL })
        );
    });

    afterEach(() => {
        vi.unstubAllGlobals();
        vi.restoreAllMocks();
    });

    it('downloads the blob with the file name and cleans up', () => {
        const blob = new Blob(['content']);
        const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {
            // The URL must stay valid until the click.
            expect(revokeObjectURL).not.toHaveBeenCalled();
        });

        triggerDownloadBlob('export.json', blob);

        const clickedLink = click.mock.contexts[0] as HTMLAnchorElement;
        expect(createObjectURL).toHaveBeenCalledWith(blob);
        expect(clickedLink.href).toBe('blob:download');
        expect(clickedLink.download).toBe('export.json');
        expect(clickedLink.isConnected).toBe(false);
        expect(revokeObjectURL).toHaveBeenCalledWith('blob:download');
    });
});
