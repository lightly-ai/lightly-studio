// Open the running LightlyStudio GUI in headless Chromium, run a flow, save screenshots.
//
// Usage: node driver.cjs [flow.cjs] [--url http://localhost:8011] [--out <dir>]
// A flow module exports `async (page, { shot, settle }) => {}`. Without a flow, the
// driver only screenshots the sample grid.
const path = require('node:path');
const fs = require('node:fs');

const VIEW_ROOT = path.resolve(__dirname, '../../../lightly_studio_view');
const { chromium } = require(path.join(VIEW_ROOT, 'node_modules/@playwright/test'));
const ONBOARDING_KEY = 'lightly-studio:onboarding-invitation:v1';
// Selects, dialogs, and switches animate. A screenshot taken at once shows half states.
const ANIMATION_MS = 800;
const GRID_TIMEOUT_MS = 30_000;
const VIEWPORT = { width: 1600, height: 1000 };

const parseArgs = () => {
    const args = { url: 'http://localhost:8011', out: 'screenshots', flow: null };
    const rest = process.argv.slice(2);
    for (let i = 0; i < rest.length; i++) {
        const arg = rest[i];
        if (arg === '--url' || arg === '--out') {
            const value = rest[++i];
            if (value === undefined) throw new Error(`${arg} needs a value`);
            args[arg.slice(2)] = value;
        } else if (arg.startsWith('--')) {
            throw new Error(`Unknown option: ${arg}`);
        } else if (args.flow) {
            throw new Error('Give only one flow file');
        } else {
            args.flow = path.resolve(arg);
        }
    }
    args.out = path.resolve(args.out);
    return args;
};

(async () => {
    const args = parseArgs();
    fs.mkdirSync(args.out, { recursive: true });
    const browser = await chromium.launch();
    const page = await browser.newPage({ viewport: VIEWPORT });
    page.on('pageerror', (error) => console.log('[page error]', error.message));
    await page.addInitScript((key) => localStorage.setItem(key, 'shown'), ONBOARDING_KEY);

    const settle = () => page.waitForTimeout(ANIMATION_MS);
    const shot = async (name) => {
        await settle();
        const file = path.join(args.out, `${name}.png`);
        await page.screenshot({ path: file });
        console.log('screenshot:', file);
    };

    try {
        await page.goto(args.url);
        await page.getByTestId('sample-grid-item').first().waitFor({ timeout: GRID_TIMEOUT_MS });
        if (args.flow) await require(args.flow)(page, { shot, settle });
        else await shot('grid');
    } finally {
        await browser.close();
    }
})().catch((error) => {
    console.error(error);
    process.exit(1);
});
