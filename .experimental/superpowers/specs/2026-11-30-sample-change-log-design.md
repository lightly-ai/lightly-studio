# Sample change log (STU-203)

Reviewers and auditors want to answer "who changed this box, and what was it before?". LightlyStudio
can't tell them today, because an edit overwrites the annotation and leaves no trace. This doc
proposes recording every annotation and caption edit and showing it on the sample page. It builds
on Leonardo's proposal in STU-203 and on a prototype we benchmarked
(`.experimental/stu-203-changelog-proto/`).

To review, read until **For humans, the design ends here**, about 80 lines.

## What users see

A History panel on the sample page, newest first:

```text
History                                 recording since <release date>
──────────────────────────────────────────────────────────────────────
Ana · 2 min ago        Moved a box (car)
Ana · 5 min ago        Changed label: truck → car
SAM3 (started by Ben)  Added 4 annotations
Ben · yesterday        Edited caption
```

It's enterprise only, for labelers and above. History starts at the release that ships it, with
nothing backfilled.

## How it works

Every write to an annotation or caption also saves who made it, when, from where (UI, API, SDK or
an operator), and the full annotation before and after. One gesture is one action with a record
per annotation it changed, so relabeling a whole track shows as one line.

The record is saved in the same commit as the edit, so if the edit fails, neither is saved.

Recording runs for every user, not only enterprise. It costs nothing we could measure (an edit takes
about 3 ms with or without it, even at 50 million records), and the undo we want to build later
needs the same records.

## Decisions

- **Record inside the ~9 backend functions that write annotations, not in the ~29 places that call
  them.** It's fewer changes, and in a crash test, recording in the callers kept the edit but lost
  its record.
- **Store the before and after as JSON, and who, when, sample and type of change as normal
  columns.** Loading a history never reads the JSON. A table with one column per annotation field
  would need a migration for every new field or annotation kind, and we added three kinds this
  year. We'd revisit this if fields start being renamed, or if customers need queries like "every
  box that moved more than 50 px".
- **Imports and cascade deletes get one summary action instead of a record per annotation.** This
  covers deleting a class, an annotation source or a collection. Full records would make a
  500k-annotation import about 20% slower. The catch is that in v1, deleting a class doesn't show
  up on the samples it touched. A follow-up adds one small record per affected sample, with no
  schema change.
- **No size limit for now.** A million edits take about 1 GB, and loading one sample's history
  takes 0.3 ms at 1 million records and 72 ms at 50 million. We'll look at retention once a
  deployment passes about 20 million records.
- **On DuckDB, a crash can lose the record of a label change or delete.** DuckDB's foreign-key
  checks force both into several commits. The panel is enterprise only, and enterprise runs on
  Postgres, where a follow-up makes each one a single commit.

## Not in v1

- Undo and redo. The records already store everything needed to restore an annotation exactly.
- A dataset-wide activity feed, and exporting history.
- History for tags, metadata and workflow steps.
- Deleting one user's entries on request (GDPR), even though the log stores emails.

## Plan

About 3 engineer-days gets a working panel. Each issue is one PR stack. The estimate assumes the
code is written with AI help and most of the time goes to review, which matches recent stacks: the
sampling stack (4 PRs, about 750 lines) merged within a day of review.

1. Record annotation and caption edits (1 day).
2. Record operator, SDK and bulk edits (1 day), after 1.
3. History API and panel (1 day), after 1, in parallel with 2.
4. The enterprise app switches the panel on (ENT team, an hour).

After that:

5. Show the before and after on the canvas, and jump to the frame on video (1 day).
6. Make deletes and label changes one commit on Postgres (1 day).
7. Show class deletions and imports in each affected sample's history.

Two existing Linear issues touch this. LIG-11316 is an older duplicate of STU-203. ENT-721, Iunir's
enterprise audit log, overlaps, so it's worth asking whether it should read from this log.

---

# For humans, the design ends here

**Everything below is for the agent or engineer who builds this.** It holds the tables, code shape,
smaller calls, measured numbers and the Linear issue texts. You don't need any of it to review the
design. Paths are relative to `lightly_studio/src/lightly_studio`.

---

## Smaller calls

1. Track changes are logged: assigning an annotation to a track, moving it to another track, and
   cuboids filled in by interpolation. Each gesture is one action.
2. Some gestures send two requests. Moving an annotation to another source is a create plus a
   delete. The frontend sends the same group id with both, so history shows one action and a
   later undo reverts both halves. A group id from another user, or first used more than 60 s
   ago, is ignored, so a stale or reused id can't merge unrelated actions.
3. Requests under `/api/v1/` count as `api`, the rest as `ui`. The SDK marks its own requests as
   `sdk`.
4. The enterprise app switches the History panel on. This needs a small matching change in the
   enterprise repo. Until it lands, the panel stays off and nothing else waits on it.
5. Deleting a dataset deletes its history. A copied dataset starts with an empty history.

## Tables

Two new tables in one Alembic revision, plus a BREAKING CHANGELOG entry for DuckDB. No backfill.

`change_action`

| Column | Notes |
|---|---|
| `action_id` | PK |
| `created_at` | |
| `dataset_id`, `collection_id` | |
| `actor_user_id` | Nullable, no FK. From `Identity.user_id`; not every auth proxy sends it |
| `actor_email`, `actor_role` | Nullable. Null means the local user, shown as "Local user" |
| `source` | `ui`, `api`, `sdk`, `operator`, `system` |
| `action_type` | e.g. `annotation.update_geometry` |
| `group_id` | Nullable, from `X-Action-Group` |
| `summary` | JSON. For imports and cascade deletes: count, source, actor |
| `reverts_action_id` | Nullable, reserved for undo |

`change_record`

| Column | Notes |
|---|---|
| `record_id` | PK |
| `action_id` | Indexed, no FK (DuckDB) |
| `created_at` | Copied from the action so the history index covers it |
| `owner_sample_id` | The image, frame, video or MCAP sequence whose history shows this change |
| `entity_type` | `annotation`, `caption`; later `tag`, `metadata` |
| `entity_id` | Indexed, no FK: the entity may be deleted |
| `op` | `create`, `update`, `delete` |
| `frame_index` | Nullable. Frame (video) or tick (MCAP) |
| `before`, `after` | JSON snapshot; null for create and delete respectively |

Index `(owner_sample_id, created_at)`. A record whose before equals its after is not written.

## Snapshots

One Pydantic model per entity type, built from the ORM rows, never by hand. Reusing the create
models means a new field with a default flows into history with no change here:

```python
class AnnotationSnapshot(AnnotationCreate):
    schema_version: Literal[1] = 1
    sample_id: UUID          # original id, so undo can restore it
    collection_id: UUID
    tag_ids: list[UUID] = []


class CaptionSnapshot(CaptionCreate):
    schema_version: Literal[1] = 1
    sample_id: UUID
    collection_id: UUID
```

Stored snapshots are never migrated. Bump `schema_version` only for a rename or a change of
meaning, and add an upgrade step for the old version where snapshots are read.

## Recording

```python
def update_bounding_box(session, annotation_id, box):
    with change_log.track_annotations(session, "annotation.update_geometry", [annotation_id]):
        details = session.get(ObjectDetectionAnnotationTable, annotation_id)
        details.x, details.y, details.width, details.height = box.x, box.y, box.width, box.height
        session.flush()  # no commit: the tracker commits the edit and its record
```

`track_annotations` (and `track_captions`):

1. Loads the before snapshots, in batches. Postgres takes at most 65,535 bind parameters per
   query; the prototype crashed deleting 200k annotations without batching.
2. Runs the body. On an exception it rolls back and re-raises.
3. Loads the after snapshots, plus any ids the body registered as created.
4. Adds one `change_action` and its `change_record` rows, then commits once.

**Nesting.** `update_parent_track` and `start_sequence_track` (which holds a `FOR UPDATE` lock)
run inside the caller's transaction with `commit=False`. A tracker opened while another is active
joins it, and only the outermost commits. A tracker inside a caller that manages its own
transaction adds its records and does not commit.

**Fixes in existing code.**
- Postgres: the annotation delete (`resolvers/annotation_resolver/delete_annotations_by_ids.py`,
  three commits today) runs in one commit, and a label change is one UPDATE.
- DuckDB: an UPDATE on an FK column of a referenced row fails (DuckDB 2.0.1), so the delete keeps
  its several commits and the record goes in the last one. The delete-and-reinsert label change
  is recorded as one `update`, not a delete plus a create.

## Who acted

```python
@dataclass(frozen=True)
class ActionContext:
    source: Literal["ui", "api", "sdk", "operator", "system"]
    actor_user_id: UUID | None = None
    actor_email: str | None = None
    actor_role: str | None = None
    group_id: UUID | None = None
```

Held in a `ContextVar`, set once per entry point:

- **API:** an `async` router-level dependency that depends on `IdentityDep`, reads
  `X-Action-Group` and `X-Action-Source`, and sets the context. It must be async: a value set in a
  sync dependency is lost before the endpoint runs (`test_contextvar.py` in the prototype). This
  keeps the replaceable `get_identity` as the one source of identity.
- **Operators:** `source="operator"` and the user who started it. Work handed to threads runs
  through `contextvars.copy_context().run`.
- **SDK:** `source="sdk"`, actor from `enterprise.connect()`. Over HTTP
  (`LIGHTLY_STUDIO_HTTP_CLIENT`) the client sends `X-Action-Source: sdk`.
- **Nothing set:** `source="system"`, no actor.

**Groups.** Each request writes its own `change_action` row with the shared `group_id`. The
history reader and a future undo treat rows with the same `group_id` as one action. No row is
updated after it's committed. A `group_id` already used by another actor, or first used more than
60 s earlier, is stored as null.

## Which operations get full records

| Operation | Logged |
|---|---|
| Single edits and deletes from any source; bulk grid actions; operators; track-wide relabel | One action, one record per changed entity |
| Bulk imports (`core/*/add_annotations.py` and similar), cascade deletes (class, source, collection) | One summary action, no records |
| Computed metadata | Nothing |

The import loaders and cascade-delete resolvers open the summary action themselves;
`create_many` and `delete_annotations_by_ids` get no detail-mode parameter.

## API and feature flag

- `GET /api/collections/{collection_id}/samples/{sample_id}/history?cursor=…`: newest first,
  paged by `created_at`, filterable by actor, date and action type.
- `sample_history` in `GET /features`. `api/features.py` reads env vars at import time and knows
  nothing about enterprise, so the enterprise app turns it on through a new field on
  `Replaceable`, the way it already swaps in `get_proxy_identity`.

## Retention

- Deleting a dataset deletes its `change_action` and `change_record` rows.
- A deep copy (`dataset_resolver/deep_copy.py`) does not copy history; its annotations get new
  ids.

## Measured numbers

Postgres in an 8 GB Docker container with default settings, laptop SSD, single runs.

| | |
|---|---|
| Disk per record | box 0.8 KB, polygon 1.6 KB, mask 2.0 KB (DuckDB mask: 5.9 KB) |
| 50M box records | 41 GB |
| Box edit with logging | ~3 ms from 1M to 50M records (3.0 ms without logging) |
| One sample's history page | 0.3 ms at 1M records, 72 ms at 50M |
| One sample with 500k records | newest 50 in 25 ms, all of them in 1.5 s |
| Import 500k boxes | 62.8 s, summary 64.0 s, full records 76.1 s |
| 32 concurrent editors | peak ~1000 → ~750 edits/s |

## Left to the builder

- Removing the double snapshot load in the tracker (it costs ~4 ms per edit in the prototype).
- `action_type` names and the summary text.
- How `owner_sample_id` and `frame_index` are found for each annotation and caption kind.
- How the work is split into PRs.

## Linear issue texts

Ready to file with the linear-lightly-studio skill. Team STU unless noted, project Workforce
management, sub-issues of STU-203, no assignee. Each body follows the Feature template.

### 1. Record annotation and caption edits in a change log

Feature · [Backend] · 1 ED · Medium

#### What and why

Reviewers and auditors can't see who changed an annotation, or what it looked like before. This
adds two tables (an action per thing a user does, a record per entity it changed) and a helper that
reads an entity before and after an edit and saves the record in the same commit as the edit. Each
API request notes who sent it, so no write function needs new parameters.

Every annotation and caption write then goes through the helper: create, move or resize, label
change, delete, track changes, and adding, editing or deleting a caption. One gesture is one
action, so relabeling a track is one action with a record per frame.

The design doc on STU-203 has the table layout and why we store the before and after as JSON.

Suggested stack: tables and helper → annotation edits → caption edits.

#### Done when

- Each annotation and caption edit, from the UI or the API, leaves one action with the before and
  after, saved together with the edit or not at all.
- Each action has its actor: user, role, UI or API.
- Label changes and deletes may miss their record after a crash, because they still take several
  commits (issue 6 fixes this on Postgres). Every other edit is safe.
- Deleting a dataset deletes its history.



### 2. Record operator, SDK and bulk edits in the change log

Feature · [Backend] · 1 ED · Medium · blocked by 1

#### What and why

Edits made by operators (SAM3, LightlyTrain inference, box propagation) or by SDK scripts don't
come through an API request, so the change log can't tell who made them. Operators record the user
who started them, and SDK scripts the user that `enterprise.connect()` already knows.

Imports and cascade deletes (deleting a class, annotation source or collection) touch too many
annotations for a record each: full records would make a 500k-annotation import about 20% slower.
They get one summary action instead, like "Imported 12,034 annotations from source X", with the
actor. Single SDK edits still get full records.

Suggested stack: operator actor → SDK actor → summary actions for imports and cascade deletes.

#### Done when

- An operator's edits show source "operator" and the user who started it, including work it runs in
  background threads.
- SDK edits show source "sdk" and the connected user, both in-process and over HTTP. Anything else
  shows as "system".
- An SDK import and each cascade delete leave one action with the count, source and actor, and no
  per-annotation records.
- Import time stays within a few percent of today.



### 3. Show a sample's history in a History panel

Feature · [Backend] [Frontend] · 1 ED · Medium · blocked by 1

#### What and why

This is the part users see. On the image, frame, video and MCAP sequence pages, a panel lists what
happened to the sample, newest first, with who, when and what changed. It answers "who changed this
box, and what was it before?" for reviewers and auditors. It's an enterprise feature, so it's off
unless the enterprise app turns it on.

Suggested stack: history endpoint and feature flag → panel with the list.

#### Done when

- An endpoint returns a sample's actions with their records, newest first, paged, filterable by
  actor, date and action type. Only labelers and above can read it.
- `GET /features` lists `sample_history` only when the enterprise app enables it, and the panel is
  hidden otherwise.
- The panel lists actions with their changes under each and loads more on scroll. A gesture that
  sends two requests (moving an annotation to another source) shows as one action.
- A page loads fast for a sample with hundreds of thousands of records.



### 4. Turn on sample history in enterprise

ENT · Feature · [Backend] · 0 ED · Medium · blocked by 3

#### What and why

The History panel is enterprise only. The enterprise app needs to switch it on when it builds the
Studio app, the same way it already plugs in the proxy identity.

#### Done when

- An enterprise deployment shows the History panel; a local run doesn't.



### 5. Preview history changes on the canvas

Feature · [Frontend] · 1 ED · Medium · blocked by 3

#### What and why

The History panel lists changes as text. Reviewers asking "what did this box look like before?"
want to see it, and on a video they want to get to the frame where it changed without scrubbing.

#### Done when

- Hovering a change shows the annotation before and after on the canvas.
- On video and MCAP, clicking a change jumps to its frame or tick.



### 6. Delete annotations and change labels in one commit on Postgres

Tech debt · [Backend] · 1 ED · Medium · blocked by 1

#### What and why

Deleting annotations takes three commits, and a label change deletes the annotation and inserts it
again. Both exist because of DuckDB's foreign-key checks, and on Postgres they mean a crash can
leave an edit without its change log record. Postgres doesn't need either workaround. A label change
as one update also takes about 3 ms instead of 8 ms.

No annotation resolver branches on the database today, so this adds the first Postgres-only commit
path there. `delete_dataset` already deletes child to parent in one commit, but it only runs on
Postgres.

#### Done when

- On Postgres, an annotation delete and a label change each run in one commit, with their change
  log record in it.
- DuckDB keeps today's behavior.



### 7. Show class deletions and imports in a sample's history

Feature · [Backend] · 0 ED · Low · blocked by 2 · **Backlog, follow-up**

#### What and why

When someone deletes a class, its annotations disappear from every sample, but the sample's history
shows nothing: v1 saves only one summary for the whole collection. A reviewer asking "who removed
my labels?" can't find out from the sample. Saving one small record per affected sample fixes that,
with no schema change. Until then, deletions made in between never show up on the sample.

#### Done when

- After a class deletion, cascade delete or import, each affected sample's history shows it with
  the count for that sample, e.g. "Ana deleted the class car, which removed 3 annotations here".
- Deleting a class with 200k annotations stays within a few percent of today's time.
