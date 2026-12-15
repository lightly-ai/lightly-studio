import { type Page, expect } from '@playwright/test';

// An annotation draws a box, or a polygon for a polygon annotation. In Edit mode, the selected
// polygon draws its part fills.
const ANNOTATION_SHAPE =
    '[data-testid="annotation_box"], [data-testid="annotation_polygon"], [data-testid="polygon-part-fill"]';

export class AnnotationDetailsPage {
    constructor(public readonly page: Page) {
        this.page = page;
    }

    private getCurrentAnnotationId() {
        const match = this.page.url().match(/\/annotations\/([^/?#]+)/);
        return match?.[1];
    }

    async waitForNavigation() {
        await expect(this.page.getByTestId('annotation-details')).toBeVisible({
            timeout: 10000
        });
        await expect(this.getSampleName()).toBeVisible({
            timeout: 10000
        });
        await expect(this.getAnnotationShape()).toBeVisible({
            timeout: 10000
        });
    }

    getSampleName() {
        return this.page.getByTestId('sample-metadata-filename');
    }

    getSampleHeight() {
        return this.page.getByTestId('sample-metadata-height');
    }

    getSampleWidth() {
        return this.page.getByTestId('sample-metadata-width');
    }

    getSampleFilepath() {
        return this.page.getByTestId('sample-metadata-filepath');
    }

    getAnnotationShapes() {
        return this.page.locator(ANNOTATION_SHAPE);
    }

    getAnnotationDeleteButton() {
        return this.page.getByTestId('delete-annotation-trigger');
    }

    getAnnotationConfirmDeleteButton() {
        return this.page.getByTestId('confirm-delete-annotation');
    }

    async deleteCurrentAnnotation() {
        // Open the confirmation popover.
        await this.getAnnotationDeleteButton().click();

        // Assert the backend actually deleted the annotation. A failed delete
        // returns a non-200 status.
        const responsePromise = this.page.waitForResponse(
            (response) =>
                response.request().method() === 'DELETE' &&
                response.url().includes('/annotations/') &&
                response.status() === 200
        );

        await this.getAnnotationConfirmDeleteButton().click();

        await responsePromise;
    }

    getAnnotationHeight() {
        return this.page.getByTestId('annotation-metadata-height');
    }

    getAnnotationWidth() {
        return this.page.getByTestId('annotation-metadata-width');
    }

    getNextButton() {
        return this.page.getByRole('button', { name: 'Next sample' });
    }

    getPrevButton() {
        return this.page.getByRole('button', { name: 'Previous sample' });
    }

    async gotoNextAnnotation() {
        await expect(this.getNextButton()).toBeVisible({ timeout: 10000 });
        const currentUrl = this.page.url();
        await this.getNextButton().click();
        await expect(this.page).not.toHaveURL(currentUrl, { timeout: 10000 });
        await this.waitForNavigation();
    }

    async gotoNextAnnotationByKeyboard() {
        // The arrow key listener mounts together with the arrow button.
        await expect(this.getNextButton()).toBeVisible({ timeout: 10000 });
        const currentUrl = this.page.url();
        await this.page.keyboard.press('ArrowRight');
        await expect(this.page).not.toHaveURL(currentUrl, { timeout: 10000 });
        await this.waitForNavigation();
    }

    async gotoPrevAnnotation() {
        await expect(this.getPrevButton()).toBeVisible({ timeout: 10000 });
        const currentUrl = this.page.url();
        await this.getPrevButton().click();
        await expect(this.page).not.toHaveURL(currentUrl, { timeout: 10000 });
        await this.waitForNavigation();
    }

    async gotoPrevAnnotationByKeyboard() {
        // The arrow key listener mounts together with the arrow button.
        await expect(this.getPrevButton()).toBeVisible({ timeout: 10000 });
        const currentUrl = this.page.url();
        await this.page.keyboard.press('ArrowLeft');
        await expect(this.page).not.toHaveURL(currentUrl, { timeout: 10000 });
        await this.waitForNavigation();
    }

    getLabel() {
        return this.page.getByTestId('annotation-metadata-label');
    }

    getLabelSelect() {
        return this.page.getByTestId('select-list-trigger');
    }

    getSvgAnnotationLabel() {
        return this.page.getByTestId('svg-annotation-text');
    }

    async setShowAnnotationTextLabels(show: boolean) {
        const responsePromise = this.page.waitForResponse(
            (response) =>
                response.request().method() === 'POST' &&
                response.url().includes('/api/settings') &&
                response.status() === 200
        );

        await this.page.getByTestId('breadcrumb-settings-button').click();
        await this.page.getByRole('tab', { name: 'Annotations' }).click();

        const toggle = this.page.locator('#show-annotation-text-labels');

        const isChecked = (await toggle.getAttribute('aria-checked')) === 'true';
        if (isChecked !== show) {
            await toggle.click();
        }

        await this.page.getByRole('button', { name: 'Save Changes' }).click();
        await responsePromise;
        await expect(this.page.getByRole('button', { name: 'Save Changes' })).not.toBeAttached();
    }

    async clickEditLabelButton() {
        await this.page.getByTestId('breadcrumb-edit-button').click();
    }

    async clickFinishEditingButton() {
        await this.page.getByTestId('breadcrumb-finish-editing-button').click();
    }

    async setLabel(label: string) {
        const responsePromise = this.page.waitForResponse(
            (response) =>
                response.request().method() === 'PUT' &&
                response.url().includes('/annotations') &&
                response.status() === 200
        );

        await this.page.getByTestId('select-list-trigger').click({ clickCount: 1 });
        const input = this.page.getByTestId('select-list-input');
        await input.waitFor({ state: 'visible' });
        await input.fill(label);
        await this.page.getByRole('option', { name: label, exact: true }).click();

        await responsePromise;
    }

    /**
     * Verifies that the current annotation has the expected dimensions.
     *
     * @param width - Expected width in pixels
     * @param height - Expected height in pixels
     *
     * @example
     * await annotationDetailsPage.verifyDimensions(326, 596);
     */
    async verifyDimensions(width: number, height: number): Promise<void> {
        await expect(this.getAnnotationWidth()).toHaveText(`${width}px`);
        await expect(this.getAnnotationHeight()).toHaveText(`${height}px`);
    }

    /**
     * Gets a tag element by its text content.
     *
     * @param tagName - The text content of the tag to find
     * @returns A Playwright locator for the tag element matching the given text
     *
     * @example
     * const tag = annotationDetailsPage.getTagByText('important');
     * await expect(tag).toBeVisible();
     */
    getTagByText(tagName: string) {
        return this.page.getByTestId('segment-tag-name').filter({ hasText: tagName });
    }

    async removeTag(tagName: string) {
        const responsePromise = this.page.waitForResponse(
            (response) =>
                response.request().method() === 'DELETE' &&
                response.url().includes('/tag/') &&
                response.status() === 200
        );

        await this.page.getByTestId(`remove-tag-${tagName}`).click();

        await responsePromise;
    }

    getZoomScale() {
        return this.page.getByTestId('zoom-scale');
    }

    async clickZoomOut() {
        const zoomScale = this.getZoomScale();
        const before = await zoomScale.textContent();
        await this.page.getByTestId('zoom-out-button').click();
        // Wait for D3 zoom transition (300ms) to settle at a new value.
        await expect(zoomScale).not.toHaveText(before!);
        await this.page.waitForTimeout(350);
    }

    async clickZoomReset() {
        await this.page.getByTestId('zoom-reset-button').click();
        // Wait for D3 zoom transition (300ms) to complete.
        await this.page.waitForTimeout(400);
    }

    getAnnotationShape() {
        const annotationId = this.getCurrentAnnotationId();
        if (annotationId) {
            return this.page
                .locator(`[data-annotation-id="${annotationId}"]`)
                .locator(ANNOTATION_SHAPE)
                .first();
        }
        return this.getAnnotationShapes().first();
    }

    async getAnnotationBoxCenterX() {
        const box = await this.getAnnotationShape().boundingBox();
        if (!box) {
            throw new Error('Annotation box bounding box is not available');
        }
        return box.x + box.width / 2;
    }

    async dragAnnotationBox(deltaX: number, deltaY: number) {
        const box = await this.getAnnotationShape().boundingBox();
        if (!box) {
            throw new Error('Annotation box bounding box is not available');
        }

        const startX = box.x + box.width / 2;
        const startY = box.y + box.height / 2;

        // Listen for the POST annotation response before the drag ends.
        // The query for count annotations is the las one that is retriggerd and we should wait
        // untill it is received.
        const responsePromise = this.page.waitForResponse(
            (response) =>
                response.request().method() === 'POST' &&
                (response.url().includes('/images/annotations/count') ||
                    response.url().includes('/annotations/count')) &&
                response.status() === 200
        );

        await this.page.mouse.move(startX, startY);
        await this.page.mouse.down();
        await this.page.mouse.move(startX + deltaX, startY + deltaY);
        await this.page.mouse.up();

        // Wait for the annotation update to be persisted and refetched.
        await responsePromise;
        await this.page.waitForLoadState('networkidle');
        // Wait one render frame so Svelte reactive updates (e.g. resetTargetBoundingBox
        // in ZoomableContainer) have propagated after the refetch.
        await this.page.evaluate(() => new Promise((r) => requestAnimationFrame(r)));
    }

    async undoLastAction() {
        const responsePromise = this.page.waitForResponse(
            (response) =>
                response.request().method() === 'PUT' &&
                response.url().includes('/annotations') &&
                response.status() === 200
        );

        await this.page.getByTestId('breadcrumb-undo-button').click();

        await responsePromise;
        await this.page.waitForLoadState('networkidle');
    }

    async redoLastAction() {
        const responsePromise = this.page.waitForResponse(
            (response) =>
                response.request().method() === 'PUT' &&
                response.url().includes('/annotations') &&
                response.status() === 200
        );

        await this.page.getByTestId('breadcrumb-redo-button').click();

        await responsePromise;
        await this.page.waitForLoadState('networkidle');
    }

    getUndoButton() {
        return this.page.getByTestId('breadcrumb-undo-button');
    }

    getRedoButton() {
        return this.page.getByTestId('breadcrumb-redo-button');
    }
}
