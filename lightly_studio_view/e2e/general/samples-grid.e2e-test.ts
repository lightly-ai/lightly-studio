import { expect, test, pressButton, isInViewport, scrollDownToGridItem } from '../utils';
import { cocoDataset } from './fixtures';

test('Shift+click adds the full range in image grid', async ({ samplesPage }) => {
    await samplesPage.getSampleByIndex(1).click();
    expect(await samplesPage.getNumSelectedSamples()).toBe(1);

    await samplesPage.getSampleByIndex(7).click({
        modifiers: ['Shift']
    });
    expect(await samplesPage.getNumSelectedSamples()).toBe(7);
});

test('selection is cleared when switching from samples view and back', async ({
    page,
    samplesPage
}) => {
    await samplesPage.getSampleByIndex(0).click();
    await samplesPage.getSampleByIndex(1).click();
    expect(await samplesPage.getNumSelectedSamples()).toBe(2);

    const annotationsMenu = page.getByTestId('navigation-menu-annotations');
    const annotationsMenuTag = await annotationsMenu.evaluate((el) => el.tagName);
    await annotationsMenu.click();
    if (annotationsMenuTag !== 'A') {
        await page.getByTestId('navigation-dropdown-annotations').click();
    }
    await expect(page.getByTestId('annotation-grid-item').first()).toBeVisible({ timeout: 10000 });

    const imagesMenu = page.getByTestId('navigation-menu-images');
    const imagesMenuTag = await imagesMenu.evaluate((el) => el.tagName);
    await imagesMenu.click();
    if (imagesMenuTag !== 'A') {
        await page.getByTestId('navigation-dropdown-images').click();
    }
    await expect(samplesPage.getSamples().first()).toBeVisible({ timeout: 10000 });
    expect(await samplesPage.getNumSelectedSamples()).toBe(0);
});

test('Label filtering shows distinct samples only', async ({ samplesPage }) => {
    // samplesPage fixture automatically navigates and loads samples

    // Filter by "book" label.
    await samplesPage.clickLabel(cocoDataset.labels.book.name);

    // There are 3 samples: 2 with a single "book" annotation and 1 with 4 "book" annotations.
    // UI should show only distinct samples (e.g. 3 samples instead of 6).
    const sampleCount = await samplesPage.getSamples().count();
    expect(sampleCount).toBe(cocoDataset.labels.book.sampleCount);
});

test('Tag filtering shows distinct samples only', async ({ samplesPage }) => {
    // samplesPage fixture automatically navigates and loads samples

    // Generate unique tag names to avoid conflicts on subsequent test runs.
    const timestamp = Date.now();
    const tag1Name = `tag_1_2_3_${timestamp}`;
    const tag2Name = `tag_3_4_5_${timestamp}`;

    // Select first 3 samples.
    const samples = samplesPage.getSamples();
    for (let i = 0; i < 3; i++) {
        await samples.nth(i).click();
    }
    expect(await samplesPage.getNumSelectedSamples()).toBe(3);

    // Create first tag.
    await samplesPage.createTag(tag1Name);

    // Clear the first selection before selecting the overlapping second range.
    for (let i = 0; i < 3; i++) {
        await samples.nth(i).click();
    }
    expect(await samplesPage.getNumSelectedSamples()).toBe(0);

    // Select next samples.
    for (let i = 2; i < 5; i++) {
        await samples.nth(i).click();
    }
    expect(await samplesPage.getNumSelectedSamples()).toBe(3);

    // Create second tag.
    await samplesPage.createTag(tag2Name);

    // Filter by both tags - should show 5 distinct samples (1,2,3,4,5), not 6.
    await samplesPage.pressTag(tag1Name);
    await samplesPage.pressTag(tag2Name);

    const sampleCount = await samplesPage.getSamples().count();
    expect(sampleCount).toBe(5);
});

test('Tags can be created from the side panel for selected samples', async ({ samplesPage }) => {
    const timestamp = Date.now();
    const tagName = `side_panel_tag_${timestamp}`;

    await samplesPage.getSampleByIndex(0).click();
    await samplesPage.getSampleByIndex(1).click();
    expect(await samplesPage.getNumSelectedSamples()).toBe(2);

    await samplesPage.createTag(tagName);

    const tagNames = await samplesPage.getTagNames();
    expect(tagNames).toContain(tagName);

    await samplesPage.pressTag(tagName);
    expect(await samplesPage.getSamples().count()).toBe(2);
});

test('text search stays active until submit or explicit clear', async ({ page, samplesPage }) => {
    await samplesPage.textSearch('dog');

    const searchInput = samplesPage.getSearchInput();
    await expect(searchInput).toHaveValue('dog');
    await expect(searchInput).not.toBeFocused();
    await expect(samplesPage.getSearchClearButton()).toBeVisible();

    await searchInput.click();
    await expect(searchInput).toBeFocused();
    await expect(searchInput).toHaveValue('dog');
    await expect(samplesPage.getSearchClearButton()).toBeVisible();

    await searchInput.fill('bear');
    await expect(searchInput).toHaveValue('bear');

    await page.waitForTimeout(200);
    await expect(samplesPage.getSearchClearButton()).toBeVisible();

    await page.keyboard.press('Escape');
    await expect(searchInput).toHaveValue('dog');
    await expect(searchInput).not.toBeFocused();
    await expect(samplesPage.getSearchClearButton()).toBeVisible();

    const resubmitResponsePromise = page.waitForResponse(
        (response) => response.url().includes('query_text=bear') && response.status() === 200
    );
    await searchInput.fill('bear');
    await page.keyboard.press('Enter');
    await resubmitResponsePromise;
    await expect(searchInput).toHaveValue('bear');
    await expect(searchInput).not.toBeFocused();
    await page.waitForTimeout(200);
    await expect(searchInput).toHaveValue('bear');

    const clearByEmptyResponsePromise = page.waitForResponse(
        (response) =>
            response.url().includes('/images/list') &&
            !response.url().includes('query_text=') &&
            response.status() === 200
    );
    await searchInput.fill('');
    await page.keyboard.press('Enter');
    await clearByEmptyResponsePromise;
    await expect(searchInput).not.toBeFocused();
    await expect(samplesPage.getSearchClearButton()).toBeHidden();

    await samplesPage.textSearch('dog');
    const explicitClearResponsePromise = page.waitForResponse(
        (response) =>
            response.url().includes('/images/list') &&
            !response.url().includes('query_text=') &&
            response.status() === 200
    );
    await samplesPage.getSearchClearButton().click();
    await explicitClearResponsePromise;
    await expect(samplesPage.getSearchClearButton()).toBeHidden();
    await expect(searchInput).toHaveValue('');
});

test('Sampling preserves a leading minus while typing a signed strength', async ({
    samplesPage
}) => {
    const { page } = samplesPage;
    await page.getByTestId('menu-trigger').click();
    await page.getByTestId('menu-sampling').click();
    await page.getByTestId('add-strategy-button').click();
    await page.getByTestId('add-strategy-typicality').click();
    await page.getByTestId('sampling-dialog-n-samples-input').fill('1');
    await page.getByTestId('sampling-dialog-tag-name-input').fill('signed strength test');
    const strength = page.getByRole('spinbutton', { name: 'Strength' });
    const submit = page.getByTestId('sampling-dialog-submit');

    await expect(submit).toBeEnabled();
    await strength.selectText();
    await strength.press('-');
    await expect(submit).toBeDisabled();
    await strength.pressSequentially('0.5');
    await expect(strength).toHaveValue('-0.5');
    await expect(submit).toBeEnabled();
});

test('Deduplication preserves partially typed distances', async ({ samplesPage }) => {
    const { page } = samplesPage;
    await page.getByTestId('menu-trigger').click();
    await page.getByTestId('menu-sampling').click();
    await page.getByTestId('add-strategy-button').click();
    await page.getByTestId('add-strategy-deduplication').click();
    await page.getByTestId('sampling-dialog-n-samples-input').fill('1');
    await page.getByTestId('sampling-dialog-tag-name-input').fill('deduplication keyboard test');
    const distance = page.getByLabel('Minimum Distance');
    const submit = page.getByTestId('sampling-dialog-submit');

    await distance.clear();
    await distance.pressSequentially('1e');
    await expect(submit).toBeDisabled();
    await distance.pressSequentially('-4');
    await expect(distance).toHaveValue('1e-4');
    await expect(submit).toBeEnabled();

    await distance.clear();
    await distance.pressSequentially('-0.1');
    await expect(distance).toHaveValue('-0.1');
    await expect(submit).toBeDisabled();
});

test('Diversity sampling creates tag with correct number of samples', async ({
    page,
    samplesPage
}) => {
    // samplesPage fixture automatically navigates and loads samples

    // Generate unique tag name to avoid conflicts.
    const timestamp = Date.now();
    const samplingTagName = `diversity_sampling_${timestamp}`;
    const nSamples = 10;

    // Create diversity sampling.
    await samplesPage.createDiversitySampling(nSamples, samplingTagName);

    // Verify success toast appears.
    await expect(page.getByText('Sampling created successfully')).toBeVisible({ timeout: 10000 });

    // Verify the new tag appears in the tags list.
    const tagNames = await samplesPage.getTagNames();
    expect(tagNames).toContain(samplingTagName);

    // The newly created sampling tag is already applied, so the grid should show the subset.
    await expect(samplesPage.getSamples()).toHaveCount(nSamples, { timeout: 10000 });
});

test('Typicality sampling creates tag with correct number of samples', async ({
    page,
    samplesPage
}) => {
    // samplesPage fixture automatically navigates and loads samples

    // Generate unique tag name to avoid conflicts.
    const timestamp = Date.now();
    const samplingTagName = `typicality_sampling_${timestamp}`;
    const nSamples = 10;

    // Metadata preparation and selection now complete in one sampling request.
    const samplingPromise = page.waitForResponse(
        (response) => response.url().includes('/sampling') && response.status() === 200
    );

    // Create typicality sampling.
    await samplesPage.createTypicalitySampling(nSamples, samplingTagName);

    await samplingPromise;

    // Verify success toast appears.
    await expect(page.getByText('Sampling created successfully')).toBeVisible({ timeout: 10000 });

    // Verify the new tag appears in the tags list.
    const tagNames = await samplesPage.getTagNames();
    expect(tagNames).toContain(samplingTagName);

    // The newly created sampling tag is already applied, so the grid should show the subset.
    await expect(samplesPage.getSamples()).toHaveCount(nSamples, { timeout: 10000 });
});

test('Similarity sampling creates tag with correct number of samples', async ({
    page,
    samplesPage
}) => {
    const timestamp = Date.now();
    const queryTagName = `similarity_query_tag_${timestamp}`;
    const samplingTagName = `similarity_sampling_${timestamp}`;
    const nSamples = 5;

    await samplesPage.getSampleByIndex(0).click();
    await samplesPage.createTag(queryTagName);

    const queryTagId = await samplesPage.getTagIdByName(queryTagName);
    expect(queryTagId).toBeTruthy();

    const samplingPromise = page.waitForResponse(
        (response) => response.url().includes('/sampling') && response.status() === 200
    );

    await samplesPage.createSampling(
        'similarity',
        nSamples,
        samplingTagName,
        queryTagId ?? undefined
    );

    await samplingPromise;

    await expect(page.getByText('Sampling created successfully')).toBeVisible({ timeout: 10000 });

    const tagNames = await samplesPage.getTagNames();
    expect(tagNames).toContain(samplingTagName);

    await expect(samplesPage.getSamples()).toHaveCount(nSamples, { timeout: 10000 });
});

test('Sampling shows error toast when tag already exists', async ({ page, samplesPage }) => {
    // samplesPage fixture automatically navigates and loads samples

    // Generate unique tag name to avoid conflicts.
    const timestamp = Date.now();
    const duplicateTagName = `duplicate_tag_${timestamp}`;
    const nSamples = 5;

    // Create the tag once (using diversity).
    await samplesPage.createDiversitySampling(nSamples, duplicateTagName);

    // Wait for success toast.
    await expect(page.getByText('Sampling created successfully')).toBeVisible({ timeout: 10000 });

    // Verify the new tag appears in the tags list.
    const tagNames = await samplesPage.getTagNames();
    expect(tagNames).toContain(duplicateTagName);

    // Test that both strategies reject duplicate tag names.
    const strategies = ['diversity', 'typicality'] as const;

    for (const strategy of strategies) {
        // Try to create sampling with the duplicate tag name.
        await samplesPage.createSampling(strategy, nSamples, duplicateTagName);

        // Verify error toast appears with tag name in message.
        await expect(
            page.getByText(`Tag with name ${duplicateTagName} already exists`)
        ).toBeVisible({ timeout: 10000 });

        // Close the sampling dialog to reset for the next iteration.
        await pressButton(page, 'sampling-dialog-cancel');
    }
});

test('We can see clicked element when navigating back from details', async ({
    page,
    samplesPage,
    sampleDetailsPage
}) => {
    await page.setViewportSize({ width: 800, height: 400 });

    const viewport = page.getByTestId('images-grid');
    await expect(viewport).toBeVisible();

    expect(await isInViewport({ element: samplesPage.getSampleByIndex(0), viewport })).toBe(true);
    expect(await isInViewport({ element: samplesPage.getSampleByIndex(30), viewport })).toBe(false);

    await scrollDownToGridItem(viewport, samplesPage.getSampleByIndex(30));

    expect(await isInViewport({ element: samplesPage.getSampleByIndex(0), viewport })).toBe(false);
    expect(await isInViewport({ element: samplesPage.getSampleByIndex(30), viewport })).toBe(true);

    await samplesPage.getSampleByIndex(30).dblclick();

    await expect(sampleDetailsPage.getSampleDetails()).toBeVisible();

    await page.goBack();

    await expect(viewport).toBeVisible();

    expect(await isInViewport({ element: samplesPage.getSampleByIndex(30), viewport })).toBe(true);
    expect(await isInViewport({ element: samplesPage.getSampleByIndex(0), viewport })).toBe(false);
});
