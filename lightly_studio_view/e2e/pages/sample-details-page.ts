import { expect, type Page } from '@playwright/test';
import { CaptionUtils } from '../caption-utils';
import { waitForRequestsToSettle } from '../utils';

export class SampleDetailsPage {
    private captionUtils: CaptionUtils;

    constructor(public readonly page: Page) {
        this.page = page;
        this.captionUtils = new CaptionUtils(page);
    }

    async pageIsReady() {
        await expect(this.getSampleDetails()).toBeVisible();
    }

    getSampleDetails() {
        return this.page.getByTestId('sample-details');
    }

    getLabelSelects() {
        return this.page.getByTestId('select-list-trigger');
    }

    getLabelInputs() {
        return this.page.getByTestId('select-list-input');
    }

    getSampleName() {
        return this.page.getByTestId('sample-metadata-filename');
    }

    getAnnotationShapes() {
        return this.page.locator(
            '[data-testid="selectable-svg-group"] :is([data-testid="annotation_box"], [data-testid="annotation_polygon"])'
        );
    }

    getNextButton() {
        return this.page.getByRole('button', { name: 'Next sample' });
    }

    getPrevButton() {
        return this.page.getByRole('button', { name: 'Previous sample' });
    }

    async gotoNextAnnotation() {
        await this.getNextButton().click();
    }

    async gotoNextSampleByKeyboard() {
        await this.page.keyboard.press('ArrowRight');
    }

    async gotoPrevAnnotation() {
        await this.getPrevButton().click();
    }

    async gotoPrevAnnotationByKeyboard() {
        await this.page.keyboard.press('ArrowLeft');
    }

    async clickEditButton() {
        await this.page.getByTestId('breadcrumb-edit-button').click();
    }

    getAnnotationShapeByLabel(label: string) {
        // Match `data-annotation-label` (always rendered), not the `data-label` text overlay that
        // only appears when the "show annotation text labels" setting is on. The edit layer draws
        // the selected polygon in place of its sample annotation.
        return this.page.locator(
            `[data-annotation-label="${label}"]:is([data-testid="sample-annotation"], [data-testid="polygon-edit-layer"])`
        );
    }

    async setLabel(label: string) {
        const responsePromise = this.page.waitForResponse(
            (response) =>
                response.request().method() === 'PUT' &&
                response.url().includes('/annotations') &&
                response.status() === 200
        );

        await this.page.getByTestId('select-list-input').fill(label);
        await this.page.getByRole('option', { name: label, exact: true }).click();
        await this.pageIsReady();

        await responsePromise;
    }

    async setFirstAnnotationLabel(label: string) {
        await this.getLabelSelects().first().click();
        await this.setLabel(label);
    }

    getUndoButton() {
        return this.page.getByTestId('breadcrumb-undo-button');
    }

    getRedoButton() {
        return this.page.getByTestId('breadcrumb-redo-button');
    }

    async deleteFirstAnnotation() {
        const responsePromise = this.page.waitForResponse(
            (response) =>
                response.request().method() === 'DELETE' &&
                response.url().includes('/annotations/') &&
                response.status() === 200
        );

        await this.page.locator('svg.lucide-trash-2').first().click();

        await responsePromise;
    }

    async undoLastAnnotationDelete() {
        // Undoing a delete creates the annotation again.
        const responsePromise = this.page.waitForResponse(
            (response) =>
                response.request().method() === 'POST' &&
                response.url().includes('/annotations') &&
                response.status() === 200
        );

        await this.getUndoButton().click();

        await responsePromise;
    }

    async redoLastAnnotationDelete() {
        // Redoing a delete deletes the annotation again.
        const responsePromise = this.page.waitForResponse(
            (response) =>
                response.request().method() === 'DELETE' &&
                response.url().includes('/annotations/') &&
                response.status() === 200
        );

        await this.getRedoButton().click();

        await responsePromise;
    }

    getAddTagButton() {
        return this.page.getByRole('button', { name: 'Add tag' });
    }

    getAddTagInput() {
        return this.page.getByPlaceholder('Tag name…');
    }

    getTagByName(name: string) {
        return this.page.getByTestId('segment-tag-name').filter({ hasText: name });
    }

    getRemoveTagButton(tagName: string) {
        return this.page.getByTestId(`remove-tag-${tagName}`);
    }

    getCreateTagOption(tagName: string) {
        return this.page.getByText(tagName, { exact: true });
    }

    getExistingTagOption(tagName: string) {
        return this.page.getByRole('option', { name: tagName, exact: true });
    }

    async openAddTagPopover() {
        await this.getAddTagButton().click();
        await expect(this.getAddTagInput()).toBeVisible();
    }

    async addNewTag(tagName: string) {
        const createTagResponse = this.page.waitForResponse(
            (response) =>
                response.request().method() === 'POST' &&
                /\/tags(?:\?|$)/.test(response.request().url()) &&
                response.status() === 201
        );
        const addToSampleResponse = this.page.waitForResponse(
            (response) =>
                response.request().method() === 'POST' &&
                response.url().includes('/add/samples') &&
                response.status() >= 200 &&
                response.status() < 300
        );

        await this.openAddTagPopover();
        await this.getAddTagInput().fill(tagName);
        await this.getCreateTagOption(tagName).click();

        await createTagResponse;
        await addToSampleResponse;
        await waitForRequestsToSettle(this.page, '/tags');
        await expect(this.getTagByName(tagName)).toBeVisible();
    }

    async addExistingTag(tagName: string) {
        const addToSampleResponse = this.page.waitForResponse(
            (response) =>
                response.request().method() === 'POST' &&
                response.url().includes('/add/samples') &&
                response.status() >= 200 &&
                response.status() < 300
        );

        await this.openAddTagPopover();
        await this.getAddTagInput().fill(tagName);
        await this.getExistingTagOption(tagName).click();

        await addToSampleResponse;
        await waitForRequestsToSettle(this.page, '/tags');
        await expect(this.getTagByName(tagName)).toBeVisible();
    }

    async removeTag(tagName: string) {
        const responsePromise = this.page.waitForResponse(
            (response) =>
                response.request().method() === 'DELETE' &&
                response.url().includes('/tag/') &&
                response.status() === 200
        );

        await this.getRemoveTagButton(tagName).click();

        await responsePromise;
        await expect(this.getTagByName(tagName)).toHaveCount(0);
    }

    // Captions

    getCaptionCount() {
        return this.captionUtils.getCaptionCount();
    }

    getNthCaption(index: number) {
        return this.captionUtils.getNthCaption(index);
    }

    getNthCaptionText(index: number) {
        return this.captionUtils.getNthCaptionText(index);
    }

    getNthCaptionInput(index: number) {
        return this.captionUtils.getNthCaptionInput(index);
    }

    async addCaption() {
        await this.captionUtils.addCaption();
    }

    async deleteNthCaption(index: number) {
        await this.captionUtils.deleteNthCaption(index);
    }

    async undoLastCaptionDelete() {
        await this.captionUtils.undoLastCaptionDelete(
            this.page.getByTestId('breadcrumb-undo-button')
        );
    }

    async updateNthCaption(index: number, text: string) {
        await this.captionUtils.updateNthCaption(index, text);
    }
}
