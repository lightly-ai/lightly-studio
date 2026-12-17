import { expect, test } from '../../utils';
import { bearSamples, cocoDataset } from '../fixtures';

test('user can change label within the selected label', async ({
    samplesPage,
    sampleDetailsPage
}) => {
    const oldLabel = cocoDataset.labels.bear.name;
    const newLabel = cocoDataset.labels.baseballBat.name;
    const updatedSampleName = bearSamples[0].name;

    const bearSamplesCount = cocoDataset.labels.bear.sampleCount;
    const baseballBatSamplesCount = cocoDataset.labels.baseballBat.sampleCount;

    // Check initial state
    await samplesPage.clickLabel(newLabel);
    await expect(samplesPage.getSamples()).toHaveCount(baseballBatSamplesCount);
    await samplesPage.clickLabel(newLabel);
    await samplesPage.clickLabel(oldLabel);
    await expect(samplesPage.getSamples()).toHaveCount(bearSamplesCount);

    // Update first sample
    await samplesPage.doubleClickFirstSample();
    await sampleDetailsPage.clickEditButton();

    await expect(sampleDetailsPage.getAnnotationShapeByLabel(newLabel)).not.toBeVisible();
    await expect(sampleDetailsPage.getSampleName()).toHaveText(updatedSampleName);
    await sampleDetailsPage.setFirstAnnotationLabel(newLabel);
    await expect(sampleDetailsPage.getAnnotationShapeByLabel(newLabel)).toBeVisible();

    // Check what changes are reflected withing the label selection
    await samplesPage.goto();
    await samplesPage.clickLabel(oldLabel);
    await expect(samplesPage.getSamples()).toHaveCount(bearSamplesCount - 1);
    await samplesPage.clickLabel(oldLabel);
    await samplesPage.clickLabel(newLabel);
    await expect(samplesPage.getSamples()).toHaveCount(baseballBatSamplesCount + 1);

    // Revert changes
    await samplesPage.doubleClickNthSample(1);
    await expect(sampleDetailsPage.getSampleName()).toHaveText(updatedSampleName);
    await expect(sampleDetailsPage.getAnnotationShapeByLabel(newLabel)).toBeVisible();
    await sampleDetailsPage.clickEditButton();
    await sampleDetailsPage.setFirstAnnotationLabel(oldLabel);
    await expect(sampleDetailsPage.getAnnotationShapeByLabel(oldLabel)).toBeVisible();

    // Check what changes are reverted withing the label selection
    await samplesPage.goto();
    await samplesPage.clickLabel(newLabel);
    await expect(samplesPage.getSamples()).toHaveCount(baseballBatSamplesCount);
    await samplesPage.clickLabel(newLabel);
    await samplesPage.clickLabel(oldLabel);
    await expect(samplesPage.getSamples()).toHaveCount(bearSamplesCount);
});
