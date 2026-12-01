---
name: run-lightly-studio
description: Run the LightlyStudio GUI against a real backend and drive it in headless Chromium to check a change end to end or take screenshots. Use when unit tests are not enough.
---

# Run LightlyStudio

The FastAPI backend serves the built SvelteKit app on one port.

- `serve.py` seeds a fresh DuckDB with a sample dataset and starts the GUI.
- `driver.cjs` opens the GUI in headless Chromium (the Playwright of `lightly_studio_view`), runs
  a flow file, and saves screenshots.

Run each command from the repository root.

## Prerequisites

```bash
make download-example-dataset
(cd lightly_studio_view && source ~/.nvm/nvm.sh && nvm use && npm ci && npx playwright install --only-shell chromium)
```

## Build the frontend (about 3 minutes)

```bash
rm -rf lightly_studio/src/lightly_studio/dist_lightly_studio_view_app
(cd lightly_studio_view && source ~/.nvm/nvm.sh && nvm use && cd ../lightly_studio && make build-lightly_studio_view)
```

The `rm` is necessary: GNU `cp` copies a rebuild into a subfolder and keeps the old app.
Rebuild after each frontend or API change. The footer of the GUI shows the commit of the build.
Compare it with `git rev-parse --short HEAD`.

## Run

Start the server as a background task, and stop it the same way. It deletes the `--db` file
first, so use a path outside the repository.

```bash
(cd lightly_studio && uv run python ../.agents/skills/run-lightly-studio/serve.py --db /tmp/ls-run.db --dataset coco)
```

| `--dataset` | Content |
|---|---|
| `coco` (default) | 128 COCO images. Sources `ground_truth` and `predictions` have the same boxes. |
| `voc-masks` | 10 VOC images. Sources `ground_truth_masks` and `predicted_masks` have segmentation masks. Use it for instance segmentation: COCO polygons are not masks. |

For parallel runs, give each server its own `--db` and a free `--port` (default 8011), and give
the driver the same `--url`. Wait for the server (at most 2 minutes), then run the driver:

```bash
curl -sf -o /dev/null --retry 60 --retry-delay 2 --retry-connrefused http://localhost:8011/ &&
  node .agents/skills/run-lightly-studio/driver.cjs --out /tmp/ls-shots
```

If `curl` fails, read the server output. Without a flow, the driver saves `grid.png`. To run a
flow, give its path as the first argument. A flow is a CommonJS module that runs when the sample
grid is loaded. Write it outside the repository, for example in your scratch folder:

```js
module.exports = async (page, { shot, settle }) => {
    await page.getByTestId('side-panel-tabs-eval').click();
    await shot('eval-panel'); // Waits for animations, then saves <out>/eval-panel.png.
};
```

Read each screenshot. A blank page is a failure.

## Gotchas

- **`npm run dev` does not work against this backend.** Its dev server sends only `/images` to the
  backend. Use the built app.
- **The backend can serve an empty page.** `make test` and the Alembic targets create an empty
  `dist_lightly_studio_view_app/index.html` when no build exists. Build the frontend.
- **Select test IDs are on the trigger.** Click the trigger, then click
  `getByRole('option', { name, exact: true })`.
- **`Executable doesn't exist at .../chromium_headless_shell-NNNN`.** Run the prerequisites again.
