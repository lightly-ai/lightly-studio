import { test, expect } from '../../utils';

// Undoing a delete creates the annotation again, and it moves to the end of the annotation
// order. Use a sample far from the start so the tests that open the first annotations are
// not affected.
const SAMPLE_INDEX = 30;

test('user can undo and redo an annotation delete', async ({ samplesPage, sampleDetailsPage }) => {
    await samplesPage.doubleClickNthSample(SAMPLE_INDEX);
    await sampleDetailsPage.pageIsReady();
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
