---
name: tutorials
description: Read before writing, editing, or reviewing a tutorial in lightly_studio/docs/docs/tutorials. Gives what makes a LightlyStudio tutorial good, the page structure, voice, code and media rules, how to register the page, and a review checklist.
---

# Tutorials

A tutorial shows one end-to-end workflow on a real, public dataset. The reader is an ML engineer
who is new to LightlyStudio. They start with nothing installed and end with a result that they
can see and measure.

A tutorial is not a reference. Do not explain every option of a feature. Link to the guide in
`docs/workflows/` for the details.

The real goal is that the reader runs the same workflow on their own data after the tutorial.
Write every step so that it is clear which parts are specific to the example dataset.

Also load the [glossary](../glossary/SKILL.md) skill. A tutorial names many user-facing concepts.

## Rules

A tutorial PR must follow these rules.

- **Measurable payoff.** The H1 promises one outcome. The Conclusion states the result that the
  reader now has, in concrete terms: an exported file, a curated subset, a measurement. If the
  workflow produces a fixed number, give it, for example "purity went from 0.081 to 0.606".
- **Voice.** Write to the reader as "you". Do not use "we". Use the present tense and short
  sentences. Use the glossary terms, for example "ingest" and not "import", "annotation class"
  and not "label".
- **Runnable code.** Each Python block is a complete file with `title="file.py"`. If the tutorial
  builds one script step by step, the text says exactly where the new code goes in that script.
- **Safe to run again.** A reader runs the scripts more than one time.
    - A download skips the work that is already done. Write a marker file after the extraction
      completes, not before.
    - Load the dataset in one of two ways. `load_or_create` keeps the earlier work.
      `ls.db_manager.connect(cleanup_existing=True)` and then `create` starts from an empty
      database. A comment above `cleanup_existing` says that it deletes all LightlyStudio data
      in the database. By default that is the local DuckDB file. If
      `LIGHTLY_STUDIO_DATABASE_URL` points to PostgreSQL, it drops all LightlyStudio tables
      there.
    - Do not call `create(name=...)` alone. It fails when the reader runs the script again.
    - Adding annotations or captions to samples that already exist adds them again on each
      run. `add_tag` is safe to run again. For a script that is not safe to run again, make it
      check first, or add `!!! warning "Run this script one time only"` with a reset path: run
      the tutorial again from the ingest step, with `cleanup_existing=True`.
- **Captioned media.** Each image and video is a `<figure>` with a `figcaption`. An image also
  has alt text that says what it shows. A video has no alt text, so its caption and its
  `aria-label` say what it shows. The caption also says what the reader must look at.
- **Registration.** The page is in `tutorials/index.md` and in both tutorial lists of
  `mkdocs.yml`. The H1 and the index card use the same title. The nav entry is
  `Tutorial N: <the same title>`.

## Page structure

Use this structure. Do not add sections that are not in it, except the optional concept
section.

````markdown
# <Verb> <outcome> <with/on dataset or model>

In this tutorial, you <do the workflow> on <dataset>. <One or two sentences: the problem
that the workflow solves, and why LightlyStudio helps.>

You will:

- <Verb> ...      (3 to 6 bullets, one per stage of the workflow)

<figure markdown>   (hero: the final result, not the first screen)

## How <the workflow> works      (optional: one short numbered list, 3 to 5 items)

## Prerequisites

- Python 3.11–3.15
- <GPU: needed or not. Disk space. Total time, and the slowest step.>

## Installation

```bash
pip install lightly-studio <other packages>
```

## Step 1: <Verb phrase>

<Why this step, one sentence.> <Script with title=.> <Run command.>
<Figure of the expected result.> <What to look at, what to do if it looks wrong.>

## Step N: ...

## Use it on your own data      (recommended)

## Conclusion

<The result, with numbers if fixed.> <Next steps.> Related guides: <links>.
````

### Step headings

Use `## Step N: <verb phrase>` when the reader must do the steps in order. This is the usual
case.

An exploration-led tutorial, where the reader asks a number of independent questions of one
dataset, has a different form. It uses `Step N:` for the setup (download, ingest, start the
GUI). After that, each `##` section is named for the question that it answers, for example
`## Find clips that are too dark`.

## Recommendations

Follow these unless there is a reason not to. A reviewer comments on them, but does not block
the PR for them.

- **Choose the dataset with care.** It is public, has a clear license, and downloads in a few
  minutes, or the tutorial offers a small slice. It has real problems for LightlyStudio to find:
  near-duplicates, wrong annotations, outliers, captions that do not match. On a clean toy
  dataset, LightlyStudio looks unnecessary.
- **Get to the GUI early.** The reader sees their data in the GUI by about Step 2. Put slow work
  (training, large downloads) later, or give a shortcut.
- **Add a checkpoint to each step.** Say what the reader must see, with a number when there is
  one: "The grid shows 9,469 images." Add a short fix for the most likely failure, as an
  admonition.
- **Add "Use it on your own data".** Say which path or loader to change (for example
  `add_images_from_path`, `add_samples_from_coco`, `add_samples_from_yolo`) and which steps
  change or stay the same.
- **Plan for drift.** GUI descriptions become incorrect first, when the GUI changes.
    - Use the Python SDK for steps that change data: ingest, tag, sample, export.
    - Use the GUI for steps that need exploration or judgment, and show each one in a
      screenshot or video.
    - Add one line that says which LightlyStudio version you recorded the media with.
- **Move long scripts out of the page.** Put a script that is longer than about 60 lines in
  `lightly_studio/src/lightly_studio/examples/example_<topic>.py` and link to it on GitHub.
- **Keep it to one sitting.** Use 5 to 9 steps. Split a longer tutorial into two. Put side
  topics, such as the history of the dataset or how the clips were made, in a `??? info` block
  or a link.

## Code

- Comments say why, not what. Good: `# Touched only after extractall returns, so an
  interrupted extraction is not mistaken for a complete one.`
- `ls.start_gui()` is the last line of a script. The text says that it blocks until the reader
  stops it.
- Say at the start which form the tutorial uses: one script for each stage, or one script that
  grows step by step.
- Give the run command after each script, with the directory that it runs from.
- Show the expected console output when it helps the reader check the step.

## Media

Host media at `https://storage.googleapis.com/lightly-public/studio/tutorials/<slug>/`. Do not
commit images or videos to the repository.

Image:

```html
<figure markdown>
  <img src="https://storage.googleapis.com/lightly-public/studio/tutorials/<slug>/<name>.png" alt="<What the image shows>" style="width: 100%; border-radius: 6px;">
  <figcaption><What the reader must look at.></figcaption>
</figure>
```

Video, for GUI actions that are hard to describe in text:

```html
<figure markdown>
  <video autoplay loop muted playsinline controls aria-label="<What the video shows>" style="width: 100%; border-radius: 6px;">
    <source src="https://storage.googleapis.com/lightly-public/studio/tutorials/<slug>/<name>.mp4" type="video/mp4">
  </video>
  <figcaption><What the video shows.></figcaption>
</figure>
```

Write GUI labels in bold, exactly as the GUI shows them: **Menu → Export**.

## Admonitions

Give each admonition a title that states its point, for example `!!! warning "Run this script
one time only"`.

| Type | Use for |
|---|---|
| `!!! note` | Context that helps the reader understand a step |
| `!!! tip` | A shortcut or a faster path |
| `!!! warning` | A mistake that loses work or gives a wrong result |
| `??? info` | An optional deep dive, collapsed by default |

## Register the page

1. Save the page as `lightly_studio/docs/docs/tutorials/<slug>.md`.
2. Add a card to `tutorials/index.md` under the matching category, with the title, the hero
   image, and a one-sentence summary.
3. In `lightly_studio/docs/mkdocs.yml`, add the page in two places:
    - the `nav:` section `Tutorials:`, as `"Tutorial N: <Title>": tutorials/<slug>.md`;
    - the `llmstxt` plugin `sections:` list, under `Tutorials:`.
4. Use relative links to other pages, for example `../workflows/embeddings.md`.

## Good and bad

Intro:

> Bad: In this tutorial, we show how to do QA on a large egocentric video dataset with
> LightlyStudio.
>
> Good: In this tutorial, you explore the Imagenette dataset in LightlyStudio and use image
> similarity to guide labeling. Reviewing images one at a time is slow.

Conclusion:

> Bad: We started by loading the images into LightlyStudio and using the embedding plot to
> explore the dataset. Then, we tagged outliers, …
>
> Good: The distilled ViT-T went from 0.081 to 0.606 purity, at the inference cost of a
> 5.5M-parameter model.

The bad conclusion only lists the steps again. The good one states what the reader got.

Checkpoint:

> Bad: Click **Embed** to open the embedding plot.
>
> Good: Click **Embed** to open the embedding plot. Each point is one image.
> `!!! note "No Embed tab?"` The tab only appears when the dataset has embeddings. …

## Review checklist

Rules. Block the PR if one fails:

- [ ] The H1 promises one outcome, and the Conclusion states the concrete result.
- [ ] The text uses "you", never "we", and the glossary terms.
- [ ] Each Python block is a complete file with `title=`, or the text says where it goes.
- [ ] Downloads and dataset loading are safe to run again: `load_or_create`, or
      `cleanup_existing=True` with a warning comment.
- [ ] Scripts that are not safe to run again check first, or warn to run one time only and
      give a reset path from the ingest step.
- [ ] Each image and video is a `<figure>`. Its `figcaption` says what the reader must look
      at. Images have alt text. Videos have an `aria-label` that says what they show.
- [ ] The page is in `index.md` and in both `mkdocs.yml` lists. The nav entry is
      `Tutorial N:` plus the same title.

Recommendations. Comment if one is missing:

- [ ] The dataset is public and quick to get, and has real problems to find.
- [ ] The reader sees the GUI by about Step 2.
- [ ] Each step says what the reader must see.
- [ ] There is a "Use it on your own data" section.
- [ ] Data changes use the SDK. GUI steps have media. The LightlyStudio version is stated.
- [ ] Scripts longer than about 60 lines are in `examples/`.
- [ ] The tutorial has 5 to 9 steps, and side topics are collapsed or linked.
