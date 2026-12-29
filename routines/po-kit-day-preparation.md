# Shared day preparation

Used by the daily review and the day page. Begin with [what is recorded](po-kit-ask-about-project/SKILL.md); follow [shared workflow](po-kit-workflow.md).

## Preparation and resume

`state/daily-review.json` is agent preparation metadata, not another register. It stores exact timezone-bearing cutoff, previous cutoff, preparation register commit/tree, source cursors observed at start, coverage, completion/partial status and outcome references; a new preparation archives the previous one in `state/daily-review-history.jsonl`. Existing day-only `last_briefing` remains compatible but is not a search boundary.

```
uv run --no-project --python 3.12 python <workspace>/tools/review.py --from <initial-directory> begin
uv run --no-project --python 3.12 python <workspace>/tools/review.py calendar-window
```

`begin` resumes an unfinished preparation by default. Reuse its scope/cutoff only when suitable for the request, with unchanged watch identity and sufficient freshness; add newly applied records to the dialogue/report. Use `begin --new` when a later bounded preparation is needed; it archives the prior metadata, including partial status, and preserves prior questions/pending work. Reports requested first may generate from a prepared state; the dialogue can reuse it and refresh afterward. A focused project's request for a portfolio review prepares from the whole portfolio, or the projects it names with `--subject`, while preserving that project's write boundary, until the PO says "all my projects": the session is then the whole portfolio's, for what it reads and what it records.

The nominal changes interval is previous preparation cutoff to current preparation cutoff. Source reads use each actual successfully applied cursor, recovering older missed intervals. Include committed changes between reviews even if collect already applied them; the helper's preparation revision/Git diff is a starting point, then inspect history and sources. Conversation completion never advances cursors. First preparation uses existing cursors or an explicitly labelled seven-day bounded initial collect.

## Fast preparation and checkpoints

Prefer this maintained command over separate context/begin/calendar/plan calls and newly drafted preparation scripts:

```
uv run --no-project --python 3.12 python <workspace>/tools/review.py --from <initial-directory> prepare --budget-seconds 300
```

It resumes a suitable unfinished preparation and returns a compact receipt with exact cutoffs, remaining preparation budget, changed/selected record IDs and artifact paths, under `state/daily-review/<review id>/`, which stays out of the register's history. Its `today` and `next_days` give the day of the week of each date: take it from there, never work it out. Read its full context once; `requests.json` and `source-plan.json` provide the approved scopes of each source and their actual settled intervals, and `calendar-window.json` provides the agenda range. It reads no source itself: every read goes through this machine's connections, below. Preparation does not classify bodies, settle collection or render reports. Use `prepare --new` for changed scope/identity or a later necessary interval; do not repeatedly restart a suitable preparation.

Read the tracker as mail and chat are read: its approved ticket, queue and tracker project scopes from `requests.json`, through the tracker's connection of this machine, from each scope's `query_from`. An old untested or unavailable capability proof is tested again as the plan's `probes_needed` and [automatic source setup](po-kit-source-readiness.md) say; a scope still skipped is not covered, never zero updates or unmapped when a watched identifier exists. A failed read keeps the last settled cutoff, records the actual error and is retried at the next review. Capture material results through the existing workflow before reporting them as applied. No background scheduler is installed.

Execute independent ready-scope reads through this machine's connections in one batch where supported. Keep pagination sequential within each scope and every shared PO command/state edit sequential. Read only permitted selected bodies. Reuse resolved chat mappings; bound missing-chat discovery by both pages and remaining preparation time. When the five-minute normal-preparation budget runs out, retain partial coverage, exact continuations and unchanged failed/unprocessed cursors, then present the useful findings and source limits. Setup/recovery has its own clock. Never report skipped reads as complete.

Before chat discovery, recompute remaining seconds from the receipt's `preparation_deadline` and the actual current time; do not reuse the initial remaining count after other source reads. If at least one second remains, discover within those seconds through the chat connection, as [chat discovery](po-kit-chat-retrieval.md) says, and keep its verified mappings in `state/chat-map.json`, `{ "entries": { "<scope id>": { "status": "resolved", ... } } }`, which the next preparation reads for each person's `discovery_status`. Otherwise retain missing mappings as partial and continue the discussion. Do not give discovery a fresh five-minute budget.

Select all completely enumerated matched scopes with one launcher call:

```
uv run --no-project --python 3.12 python <workspace>/tools/po.py selectbatch <manifest.json> -Now <preparation-cutoff>
```

The manifest is `{ "preparation_id": "from prepare", "cutoff": "exact cutoff", "batches": [{ "source": "mail", "scope": "approved scope ID", "generation": "from source plan", "metadata": "path to matched metadata JSON", "complete": true, "detail": "actual paging receipt and unsupported version limits" }] }`. Each metadata file is the array of matches [collect sources](po-kit-collect-sources.md) describes, each match with its `scope`. Relative metadata paths resolve beside the manifest. Incomplete enumeration stays in coverage/continuation, outside this complete-enumeration manifest. Selection enforces one cap per source across batches, preserves the existing selector's exact receipts and emits deferred scopes without a receipt. Only processed selected bodies and an authorised whole-collection apply can settle those receipts; selection itself writes no cursor or record: do what its `next` says, before any question to the PO. Keep the returned JSON in a working artifact and expose counts/paths rather than repeatedly printing it.

After asking a material question, retain its exact checkpoint once:

```
uv run --no-project --python 3.12 python <workspace>/tools/review.py dialogue waiting --question "Exact pending question" --question-id "interactive tool ID"
uv run --no-project --python 3.12 python <workspace>/tools/review.py dialogue discussing --resolution "Actual PO answer or explicit deferral"
```

These are preparation metadata, not register decisions. Preserve the existing pending question during an interruption. Completion refuses a waiting checkpoint until its actual answer/deferral is recorded; elapsed time cannot resolve it. Capture agreed outcomes through the usual preview/apply route.

Keep established captures immediate, using `-DeferMorning` on the workspace's launcher for review saves. Update/render the report at a coherent checkpoint, explicit page request or review completion/interruption. State saved versus refresh-pending between checkpoints; render and validate before linking a page as current. Preserve the normal immediate-refresh behaviour outside a review. Sync changed repositories at a real task boundary rather than after each status sentence.

## Bounded source reads

For mail, follow [bounded mail retrieval](po-kit-mail-retrieval.md), including mailbox locations, independent correspondent/keyword queries, one-off permission and the completion criterion. Reuse its actual query receipts when recording coverage.

For chat, follow [discovery and incremental collection](po-kit-chat-retrieval.md). Initialization discovers native chat IDs across metadata pages once; retain verified mappings. Resume incomplete discovery and check still-missing conversations incrementally. Message collection remains bounded by each scope's last settled cutoff and this preparation cutoff; an old chat or probe does not reset it.

Use [automatic source setup](po-kit-source-readiness.md) for capability proofs, watch suggestions and per-entry catch-up. `begin` refreshes its state/questions automatically; collect also runs `readiness refresh`. The plan supplies scoped intervals: run `select <source> <matched-metadata.json> <scope-id> -Now <preparation-cutoff>` and settle its `scope_read`. The global form below applies only to legacy sources without scoped watches. An old global cursor never settles a new entry.

Reuse [collect sources](po-kit-collect-sources.md) and [collect](po-kit-collect.md) for matched metadata, selection, classification and collection envelopes. Apply the local capture/preservation authority in the shared workflow. Read only permitted watch scope; connection health is not coverage. Use the connection this machine declares for the source as primary path and inspect its actual parameters/pagination capabilities. With no confirmed mapping, record `unmapped`; do not broaden the search.

Run `select <source> <matched-metadata.json> -Now <preparation-cutoff>` through the workspace's launcher, preserving native fractional timestamps and stable item/version IDs. Enumerate the complete bounded metadata interval before claiming complete coverage; open only selected bodies. Pagination, ties and a reached cap must be retained, with continuation explicit. A failed read/apply leaves its cursor unchanged. New watch identity/scope requires explicitly bounded backfill reconciled against existing coverage; source-level cursors do not certify a newly mapped thread. If a connection cannot safely enumerate/reconcile it, retain the gap rather than reset the cursor.

For the tracker, include updates and new articles on existing watched tickets, using native ticket/update/article version IDs; a created-ticket-only query is incomplete. For mail and chat edits, use the relevant available change/version timestamps and enumerate replies where needed. Explain any unsupported edit/delete coverage. Never claim a precise interval is complete when the connection cannot enumerate it.

Use the source selector's returned `sources_read` unchanged in the collection envelope; only successful collection settlement establishes an applied cursor. Pending collection is `pending` coverage, distinct from applied capture. Do not manufacture a fresh zero-item success from a health probe or incomplete enumeration.

## Agenda

Read the calendar as `connections.json.calendar` declares it, as step 1 of [the day page](po-kit-create-day-page/SKILL.md) reads it, for the helper's previous working day, today and next ten working days. Follow every page in that bounded range. Filter to the working days, omit declined events and write what you read in `state/calendar.json`, the calendar snapshot, in the format of `AGENTS.md`, replacing the last one: the day page, the briefs and the day plan read it. Timed meetings retain start/end offsets, title, displayed attendees and accepted/tentative status; absence all-day events become one entry per working day. Preserve title/attendee ambiguity when project association is unconfirmed. Store actual `read_at`; a failed refresh retains old evidence as stale, and must not label it current. Calendar invitations prove plans, not meeting outcomes. Calendar free time is personal availability, not committed team capacity.

Retain each native calendar event identifier as `id` when supplied. Preserve it through refreshes and note capture as described in [meeting occurrence and project evidence](po-kit-meeting-context.md). `kind: weekly` identifies an explicitly confirmed PO portfolio weekly; never derive it from generic weekly wording, shared invitees or another team's recurring meeting. When native identity is unavailable, retain that limitation and use exact start/title only if the occurrence is unique.

## Dedicated weekly preparation

During every interactive daily review:

1. Check the current date/time in the configured workspace timezone and identify the next sponsor weekly in the eligible agenda. Use `weekly_meeting_ids` of the settings or `kind: weekly` in the snapshot, never its title, and confirm the sponsor association when ambiguous. State its actual date/time and whether tentative. The invitation is the planning basis; the weekly report's rolling dates are not calendar evidence.
2. Check whether preparation is complete or an agreed preparation block already exists. When preparation is outstanding, discuss it now and propose a dedicated PO-and-agent block before the meeting, with a concrete date, start/end and purpose. Fit it around verified meetings, working hours, absences and buffers; reuse an existing suitable block. The purpose is to review updates, decisions, blocked points and next steps together before generating the weekly.
3. Let the PO accept or adjust the proposed timing. Retain the accepted block through the existing day-plan/review follow-through and normal capture workflow. An unanswered proposal stays pending; an explicit deferral retains the PO's agreed follow-up date. Planning is resolved only when a block is agreed, preparation is already complete, or the PO explicitly leaves it pending or defers it.
4. A block accepted for a later day is booked with `bookings session`, as [book the agreed day](po-kit-day-plan.md#book-the-agreed-day) says; one of today goes in the day plan. At subsequent daily reviews, check that preparation's progress until complete. Bring back a missed block, unresolved preparation or a moved weekly with a concrete revised proposal. Keep the existing agreement when it still fits.
5. At the agreed preparation moment, initiate the [weekly](po-kit-prepare-weekly/SKILL.md) with the PO. Reuse known answers, resolve the required capacity/other-point inputs, and prepare and verify the synthesis, public presentation and private notes. Record the actual result and remaining questions before returning to the daily discussion.

If the agenda is unavailable, stale, has no upcoming weekly in the checked range or leaves the meeting ambiguous, state that limit and ask the PO to confirm the date or meeting; retain it as pending. A standalone morning-report request may show the preparation suggestion and its status, while the daily review owns the timing discussion.

## Coverage and completion metadata

Write an array to a local coverage draft, one entry per configured source including notes and calendar. Each entry has `source`, `status` (`covered`, `partial`, `unavailable`, `unmapped`, `off`, `pending`) and factual `detail`, which the PO reads on the day page: for the notes, `Two notes read.` or `No new note.`, without their folder, which `prepared` refuses. Covered/partial collection entries add `from` and `through`: the actual effective read/settled interval, never beyond the preparation cutoff. Calendar coverage uses the inspection cutoff in these fields and states the event-date range and actual read time in `detail`; it is agenda coverage, not a message cursor. Preserve capped ranges, unsupported versions, source-as-of and next continuation in detail. A source whose scope the plan still skips is never `covered`: `prepared` refuses it. Nor is a source of the collect, the notes aside, `covered` or `partial` without a collect of it applied after the previous preparation's cutoff, or, before a first preparation, on its day, as the morning's collect is: found and read is not collected, and `prepared` refuses it until the collect is applied, or it is recorded `pending` or `unavailable` with the reason. Its `through` is then that collect's actual cutoff, never later. Then:

```
uv run --no-project --python 3.12 python <workspace>/tools/review.py prepared <coverage.json>
uv run --no-project --python 3.12 python <workspace>/tools/review.py finish complete --ref <working-note-or-record-reference>
```

Complete means the review conversation is sufficiently resolved, including a valid no-action outcome; source coverage may still be partial. Use `finish partial` on interruption, after retaining established results and deferred questions. Completion/partial timestamps are separate from preparation. Refresh report notes and render after completion; any report of an unfinished review must show partial status and the actual coverage limits.
