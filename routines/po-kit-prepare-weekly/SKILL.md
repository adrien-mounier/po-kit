---
name: po-kit-prepare-weekly
description: Generate the verified weekly synthesis, meeting presentation, private PO notes and single-slide email visual; retain agreed work for the next weekly. Use when the PO says "weekly", for weekly preparation, debrief reporting or a weekly visual to paste in email.
---

Read [workspace resolution](../po-kit-workspace-resolution.md), resolve the declared PO workspace, and read its local `AGENTS.md` and context. Paths below are relative to that workspace. Call the register tool as its `AGENTS.md` says. The presentation's layout is selected, so no design-choice question is needed.

# Weekly synthesis, presentation and private notes

The original synthesis and mail-draft behavior remain. The same invocation also generates `views/weekly/<today>/presentation.html` and `notes.html`, and persists the agreed plan through the tool. Correct the register or source selections and regenerate; never hand-edit generated HTML. The public page never links to the private page. Nothing is sent or scheduled.

## 1. Check the register

**First, when the news was last read.** The weekly holds what is recorded, and reads no mail, ticket nor note. When the latest `cutoff` of `state/last-collect.json` is before today, say it and ask, once: `The news was last read on Friday at 9:10. Shall we do a daily first, or go on?` On a daily, follow [the daily](../po-kit-start-daily/SKILL.md), then come back here. An answer given ahead counts; without such a file, no news was ever read: go on.

Run `check`. If the last line counts any error, show the errors from `views/check-report.md` with their rules and stop. No synthesis, presentation or draft may be offered as current. Warnings allow work to continue and are reported at the end. Stage configuration and project progress are checked by the same proposal/check path as other register facts.

## 2. Resolve the period and the PO's words

Read the workspace clock. The period starts at the latest synthesis filename strictly before today in `views/weekly/`; do not derive facts from the old synthesis prose. With none, the PO supplies the start date. The report covers that date through yesterday; the current portfolio is frozen as of this invocation. The plan covers today through today + 6; the next weekly is today + 7. These are rolling dates, not a fixed weekday.

Team capacity is the PO's exact sentence, or the explicit answer that there is nothing to say. The PO may also provide zero to three other points to discuss. Reuse answers already supplied. Ask for all missing information in one message, including the start date only when needed. Do not invent capacity or other points, and do not convert the PO's private workload into a team-capacity claim. An explicit “nothing else” means `other_points: []`.

## 3. Prepare one frozen export

Run `weekly prepare <since>`. It runs the unchanged export and returns a run identifier and two internal files:

- `state/weekly-preparations/<run>.md`: original export, stamp and portfolio.
- `state/weekly-preparations/<run>.json`: the same committed register plus structured dates, source levels, stages, measurements, current calendar milestones, morning workload and the prior agreed-plan receipt.

Read both. They are working inputs, not public attachments. All subsequent outputs use this one preparation. If settings, register or relevant source snapshots change before write, prepare again; do not edit a frozen preparation. No collection, cursor settlement or pending-proposal replacement is part of this command.

## 4. Write the original seven-block synthesis

Use the unchanged `template-en.md` or `template-fr.md`, according to `settings.json.languages.sponsor`. Write `views/weekly/<today>.md` as UTF-8 without BOM, replacing today's synthesis when regenerating.

- Copy the stamp and portfolio from the frozen export character for character, including spaces, tables and headings.
- Keep all seven headings, their order and set phrases unchanged; fill every template passage.
- Every record statement in blocks 2–5 cites the export identifier in square brackets. Preserve other brackets in source titles, such as ticket references.
- Every fact, date and person comes from the export. The PO's capacity sentence and period start are the original permitted exceptions.
- Value delivered uses the latest measured value, its measurement date, baseline and target, without derived gaps or calculations. Measurements in the period come first as the export orders them. Use the template's exact empty statements.
- Preserve fact/reported/hypothesis levels: facts plainly, reported information attributed, hypotheses identified as such. Keep missing owners, dates, measurements and targets visibly missing.

## 5. Select source-bound presentation lines

Write `state/weekly.json`, the only additional agent-owned input. Use this shape:

```json
{
  "run": "<the identifier from prepare>",
  "subjects": {
    "<active subject id>": {
      "changed": {"record": "<id>", "field": "notes", "quote": "<exact source sentence>"},
      "this_week": [{"record": "<id>", "field": "title"}],
      "next": [{"record": "<id>", "field": "next_step"}],
      "blocking": []
    }
  },
  "decisions": {},
  "proposed": [{"record": "<id>", "field": "next_step"}],
  "plan_results": {"<agreed or proposed step id>": {"record": "<id>", "field": "notes"}},
  "capacity": {"text": "<the PO's exact sentence>"},
  "other_points": []
}
```

Use `{"none": true}` for explicit no capacity point. Omit `changed` for an unchanged project; include it for every changed project. Unneeded lists may be empty. Each line binds one current exported record and one textual field: `title`, `notes`, `next_step`, `problem`, `expected_gain`, `started_sign`, or a textual `history.<index>.new`. Without `quote`, the whole field is selected. A quote must be a whole source line or sentence; arbitrary substrings and invented paraphrases are refused. Optional `attribution` must exactly equal that record's `source.where`. The tool preserves evidence level; do not hide reported or hypothetical wording.

`decisions` may select neutral `title` and `consequence` lines by pending decision id using the same binding shape. The public decision card must not name its awaited actor; that actor belongs in private notes or a factual overdue block. Missing consequences remain missing. Do not supply percentages, movement words, values, stage status, date arithmetic, agreed flags or counts: the tool computes those from records.

Active Now/Next projects are shown by default. When the PO explicitly requests a Later project in the meeting, add its identifier to `subjects`; this includes its dashboard row, detail and relevant decisions/plan without changing its register horizon or creating commitments. Other Later projects remain a closing line; closed or unknown projects are refused. All source, scope and reporting-period checks still apply. New takes precedence over stage passed, postponed, in progress and no change. Blocking is a separate flag and counts blocking points. `blocking` adds only an evidenced current blocking point. `proposed` holds suggestions still needing agreement; an existing commitment must not be relabelled proposed. The optional `plan_results` map selects an exact expected-result sentence for a current plan step, from the same project. An omitted result stays visibly unspecified. A proposal's assignee remains to be agreed; a project's recorded next date is shown, retaining any unconfirmed status.

## 6. Verify and generate all outputs

Run the original `verify views/weekly/<today>.md`. Correct from the frozen export on failure and verify once more. A second failure removes that synthesis and ends without a mail draft. If a presentation from an earlier same-day attempt exists, invalidate it with the weekly tool; never leave it offered as current after a refusal.

After the original verifier succeeds, run `weekly write`, then `weekly verify <today>`. The command checks the original synthesis, its exact stamp/portfolio, seven headings, source-bound lines and current inputs before writing both HTML files. It preserves an invalid/replaced same-day bundle in the tool's recovery archive and removes its current path. A refusal needs a corrected preparation/input, not a hand edit. Do not draft mail until both verifiers succeed.

The public file opens on the progress dashboard, with keyboard/click project details, then decisions/blocks, next week's plan and a value annex. Browser print produces only the first three summary screens. Private notes stay beside it, unlinked from it, and print as one A4 page. Both work without network; no JavaScript leaves all project details readable under their anchors.

The tool records current agreed commitments in `state/weekly-history/<today>.json`. It reads the latest prior completed weekly at the next invocation, follows normal record replacements, and marks those commitments done or not done from the current register. Regenerating today does not replace the prior week's reference with today's plan.

## 7. Leave the original mail draft when allowed

Only when `connections.json.mail.mode` is `connector` and `drafts` is `true`, create one draft for the PO's review. Use `settings.json.sponsor.email`; if empty, create none and report the missing recipient. Its subject line: weekly synthesis and today's date, in the sponsor's language. Body: exactly the stored seven-block synthesis, removing only bracket pairs made entirely of record identifiers and the preceding space; keep ticket-reference brackets. Do not attach the private notes, turn the HTML into the mail body, or send the draft. If drafting is unavailable, the stored files remain the outputs. The verified synthesis remains unchanged if the PO edits the draft later.

Return links to the synthesis, public presentation and private notes; report the draft outcome, warnings and source coverage. A completed local demonstration is not evidence of a real weekly meeting or an independent scheduler.

## Weekly email visual

For the PO's weekly minutes email, prepare exactly one slide as a visual to paste inline in the email body. The primary deliverable is a high-resolution PNG; an editable one-slide PowerPoint or one-page PDF may accompany it. Do not substitute a multi-slide deck or the internal interactive presentation. This communication format does not change the verified seven-block synthesis or meeting presentation above.

Select a concise recipient-safe summary from the verified weekly preparation or PO-confirmed debrief: essential decisions, priority actions with owners, and dates or unknowns that matter. Keep details in the minutes text. Apply the PO's communication exclusions to the visual and mail, preserving personal actions in internal follow-up. Do not import outcomes from other meetings or infer dates, access grants or group membership totals.

Use `tools/weekly/email_visual.py` in the workspace with a curated UTF-8 JSON input containing `title`, `subtitle`, `cards` (up to six `{title, paragraphs}` entries) and `footer`. Keep internal source mappings and exclusions in a separate working note. Run `uv run --no-project --python 3.12 --with reportlab --with python-pptx --with pypdfium2 python tools/weekly/email_visual.py <input.json> <output-prefix>` from the workspace. The renderer outputs one PNG, one-page PDF and one-slide PPTX, and refuses overflowing content. It is the only part of the kit that needs packages beyond the standard library: without them it names the missing packages and stops. Shorten the selection rather than shrinking text or adding slides.

Inspect the PNG at typical email display width, check recipient exclusions and read back PDF/PowerPoint text. Return the PNG first and explain that it is for insertion into the mail body. Sending still requires approval of the draft. If the PO explicitly requests a presentation deck instead, retain that request's format.

## Morning continuity

The morning identifies the PO portfolio weekly only by a native event ID in configured `weekly_meeting_ids` or explicitly confirmed `kind: weekly`. Generic weekly/point hebdo wording and `weekly_words` never authorise portfolio aggregation or PO weekly controls. Follow [meeting occurrence and project evidence](../po-kit-meeting-context.md) for exact identity and confirmed scope. Its positively identified meeting block opens the verified current presentation and private notes, or offers to prepare them. The next invocation-driven daily review uses the latest agreed-plan receipt to ask what was completed, what decisions were taken, and which proposals became commitments. Capture the PO's answers through normal proposals and local capture authority; do not write record files or infer agreement from presentation wording. The rebuilt morning uses this same hook.
