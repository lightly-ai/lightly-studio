---
name: run-lightly-studio
description: Run, start, launch, or screenshot the LightlyStudio GUI against a real backend, and drive it in a headless browser to check a frontend or backend change end to end (click through a dialog, start an evaluation, take screenshots for a PR). Use when unit tests are not enough and you need to see the app working.
---

# Run LightlyStudio

LightlyStudio is a FastAPI backend that serves the built SvelteKit app on one port. To drive it:

1. `serve.py` seeds a fresh DuckDB with a sample dataset and starts the GUI.
2. `driver.cjs` opens the GUI in headless Chromium (Playwright from `lightly_studio_view`), runs a
   flow file, and saves screenshots.

All paths are relative to the repository root. The skill directory is
`.agents/skills/run-lightly-studio/` (`.claude/skills/run-lightly-studio` links to it).

## Prerequisites

- `uv`, and `nvm` with the Node version in `lightly_studio_view/.nvmrc`.
- Frontend dependencies and the Playwright browser:

```bash
cd lightly_studio_view && source ~/.nvm/nvm.sh && nvm use
npm ci
npx playwright install --only-shell chromium
```

## Build the frontend (about 3 minutes)

The backend serves `lightly_studio/src/lightly_studio/dist_lightly_studio_view_app/`. Build the
real app into it. The target also exports `openapi.json` and regenerates the API client.

```bash
cd lightly_studio_view && source ~/.nvm/nvm.sh && nvm use && cd ../lightly_studio
make build-lightly_studio_view
```

Rebuild after each frontend or API change. The footer of the GUI shows the commit of the build,
for example `v1.5.0 (dev: 15edf8407)`. Compare it with `git rev-parse --short HEAD`.

## Run (agent path)

Start the server in the background. It is ready in about 30 seconds. Use a database file outside
the repository: the script deletes the file first.

```bash
cd lightly_studio
uv run python ../.agents/skills/run-lightly-studio/serve.py --db /tmp/ls-run.db --dataset voc-masks
```

| `--dataset` | Content |
|---|---|
| `coco` (default) | 128 COCO images. Annotation sources `ground_truth` and `predictions` have the same boxes. |
| `voc-masks` | 10 VOC images. Sources `ground_truth_masks` and `predicted_masks` have one segmentation mask for each class. |

`--port` sets the port. The default is 8011, so the server does not clash with the E2E server on
8001.

Wait for the server, then run the driver from the repository root:

```bash
until curl -sf -o /dev/null http://localhost:8011/; do sleep 2; done
cd lightly_studio_view && source ~/.nvm/nvm.sh && nvm use && cd ..
node .agents/skills/run-lightly-studio/driver.cjs --out /tmp/ls-shots
node .agents/skills/run-lightly-studio/driver.cjs \
  .agents/skills/run-lightly-studio/flows/instance-segmentation-evaluation.cjs --out /tmp/ls-shots
```

- Without a flow, the driver saves `grid.png`, a screenshot of the sample grid.
- A flow is a CommonJS module:
  `module.exports = async (page, { shot, settle }) => { ... }`.
  - `page` is a Playwright page. The sample grid is already loaded.
  - `shot('name')` waits for animations and saves `<out>/name.png`.
  - `settle()` only waits.
- Write a new flow in `flows/` for each check. `flows/instance-segmentation-evaluation.cjs` is the
  model: it opens the evaluation panel, picks options, moves the IoU slider, logs the request body,
  and takes screenshots.
- Read each screenshot. A blank page is a failure (see Troubleshooting).

Stop the server with `pkill -f run-lightly-studio/serve.py`. A background task that ran it then
reports exit code 144. That is expected.

## Run (human path)

Start `serve.py` as above and open http://localhost:8011.

## Gotchas

- **`npm run dev` does not work against this backend.** `PUBLIC_LIGHTLY_STUDIO_API_URL` is `/`, and
  the Vite dev server sends only `/images` to the backend. Use the built app that the backend
  serves.
- **The backend can serve an empty page.** `make test` and Alembic targets create an empty
  `dist_lightly_studio_view_app/index.html` when no build exists. They keep a real build.
- **Select test IDs.** The test IDs of the custom `Select` are on the trigger. Click the trigger,
  then click `getByRole('option', { name, exact: true })`. `exact` matters when one name contains
  another.
- **The IoU slider.** Its test ID is on the root element. Focus the inner `getByRole('slider')`
  and press `ArrowRight`. One press adds 0.05.
- **Screenshots during animations.** A screenshot taken just after a click can show a closing
  dropdown over the form, or a switch in its old state. `shot()` waits 800 ms first.
- **The onboarding dialog.** It covers the page on the first load. The driver sets
  `lightly-studio:onboarding-invitation:v1` in `localStorage` to skip it, the same as the E2E
  tests.
- **COCO data cannot test instance segmentation.** COCO polygons import as polygon annotations,
  and the evaluation accepts only `segmentation_mask` sources. A COCO source with a few RLE masks
  is a mixed source, and the dialog does not offer it. Use `--dataset voc-masks`. Each VOC mask
  covers a full class, so the metric values are not realistic. The flow through the GUI is the same.

## Troubleshooting

- **`browserType.launch: Executable doesn't exist at .../chromium_headless_shell-NNNN`.** `npm ci`
  installed a new Playwright version. Run `npx playwright install --only-shell chromium` in
  `lightly_studio_view`.
- **`make static-checks` reports hundreds of type errors in files that you did not change.** The
  gitignored generated files are stale. Run
  `cd lightly_studio && uv run src/lightly_studio/export_schema.py`, then in `lightly_studio_view`
  run `npm run generate-api-client` and `npm run generate-language`.
- **ESLint fails with `TypeError: object is not iterable` in `eslint.config.js`.** `node_modules` is
  older than the lockfile. Run `npm ci`.
- **The driver times out on `sample-grid-item`.** The server is not ready, the dataset is empty, or
  the backend serves the empty mock page. Check the footer version and rebuild.
