import { test, expect } from '../../utils';

// Undoing a delete creates the annotation again, and it moves to the end of the annotation
// order. Use the only sample with a toothbrush: no other test opens it, and the label filter
// finds it whatever the order of the samples is.
const LABEL = 'toothbrush';
const SAMPLE_NAME = '000000500271.jpg';

test('user can undo and redo an annotation delete', async ({ samplesPage, sampleDetailsPage }) => {
    await samplesPage.clickLabel(LABEL);
    await expect(samplesPage.getSamples()).toHaveCount(1);
    await samplesPage.doubleClickFirstSample();
    await sampleDetailsPage.pageIsReady();
    await expect(sampleDetailsPage.getSampleName()).toHaveText(SAMPLE_NAME);
    await sampleDetailsPage.clickEditButton();

    const boxes = sampleDetailsPage.getAnnotationBoxes();
    await expect(boxes.first()).toBeVisible();
    const countBefore = await boxes.count();

    await sampleDetailsPage.deleteFirstAnnotation();
    await expect(boxes).toHaveCount(countBefore - 1);

    await sampleDetailsPage.undoLastAnnotationDelete();
    await expect(boxes).toHaveCount(countBefore);

    await sampleDetailsPage.redoLastAnnotationDelete();
    await expect(boxes).toHaveCount(countBefore - 1);

    // Restore the annotation for other tests.
    await sampleDetailsPage.undoLastAnnotationDelete();
    await expect(boxes).toHaveCount(countBefore);
});
