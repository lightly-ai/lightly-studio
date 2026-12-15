import { expect, test } from '../../utils';

test('the mask preview lets subsequent polygon clicks and drags reach the image', async ({
    page,
    samplesPage,
    sampleDetailsPage
}) => {
    await samplesPage.doubleClickFirstSample();
    await sampleDetailsPage.pageIsReady();
    await sampleDetailsPage.clickEditButton();
    await page.getByRole('button', { name: 'Polygon tool' }).click();
    await page.getByRole('button', { name: 'Save as mask' }).click();

    const area = page.locator('rect[role="button"][style*="cursor: crosshair"]').first();
    const vertices = page.getByTestId('polygon-draft-vertex');
    await area.click();
    await expect(vertices).toHaveCount(1);
    await expect(page.locator('foreignObject > canvas:visible').first()).toBeVisible();

    const box = await area.boundingBox();
    if (!box) throw new Error('Missing mask drawing area');
    const x = box.x + box.width / 2;
    const y = box.y + box.height / 2;
    const offset = 80;
    await page.mouse.click(x + offset, y);
    await expect(vertices).toHaveCount(2);
    await page.mouse.move(x + offset, y + offset);
    await expect(vertices).toHaveCount(2);

    await page.mouse.down();
    await page.mouse.move(x, y + offset, { steps: 10 });
    await page.mouse.up();
    await expect.poll(() => vertices.count()).toBeGreaterThan(3);
    await page.keyboard.press('Escape');
    await expect(vertices).toHaveCount(0);
});
