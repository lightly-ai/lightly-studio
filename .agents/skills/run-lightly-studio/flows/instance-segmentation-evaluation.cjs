// Start an instance segmentation evaluation with IoU 0.70 and any-class matching.
// Needs the server from `serve.py --dataset voc-masks`.
const pickOption = async (page, selectTestId, optionName) => {
    await page.getByTestId(selectTestId).click();
    await page.getByRole('option', { name: optionName, exact: true }).click();
};

module.exports = async (page, { shot, settle }) => {
    page.on('request', (request) => {
        if (request.method() === 'POST' && request.url().endsWith('/evaluation/runs')) {
            console.log('request body:', request.postData());
        }
    });
    await page.getByTestId('side-panel-tabs-eval').click();
    await page.getByTestId('evaluation-runs-add-button').click();
    await pickOption(page, 'evaluation-type-select', 'Instance Segmentation');
    await pickOption(page, 'gt-source-select', 'ground_truth_masks');
    await pickOption(page, 'pred-source-select', 'predicted_masks');

    // The slider moves in steps of 0.05 from the default 0.50.
    const thumb = page.getByTestId('iou-threshold-slider').getByRole('slider');
    await thumb.focus();
    for (let step = 0; step < 4; step++) await thumb.press('ArrowRight');
    await page.getByTestId('classwise-switch').click();
    await shot('evaluation-dialog');

    await page.getByTestId('trigger-evaluation-submit').click();
    await page.getByText('Evaluation started').waitFor({ timeout: 30000 });
    const run = page.locator('[data-testid^="evaluation-run-item-instance_segmentation"]').first();
    await run.waitFor({ timeout: 60000 });
    await settle();
    await run.click();
    await page.getByTestId('confusion-matrix').waitFor({ timeout: 60000 });
    console.log(
        'config:',
        (await page.getByTestId('evaluation-run-config').innerText()).replace(/\n/g, ' ')
    );
    await shot('evaluation-run-details');
};
