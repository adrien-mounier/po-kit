---
name: morning
description: Start the PO's day. Run a collect that records the plain facts at once and leaves the interpreted lines waiting, read the calendar into the calendar snapshot, write its notes for the page (today's meetings, the actions to do first, the messages awaiting the PO's reply) and the backlog alerts, have the register tool write the morning page, views/morning.html, the day page that follows the day plan the PO agreed, or the calendar's meetings until one is agreed, then tell the PO in two lines what the page holds and offer the daily review, which holds the dialogue: this routine asks no questionnaire of its own. Inside or right after a daily review, it writes the page again from what the review prepared. Also gives the brief of any meeting on request, tied to its exact occurrence. Use when the PO says "morning", asks for the morning page or to refresh it, or asks "brief me for the 14:00"; an interactive review is the daily routine.
---

Before this routine, read [workspace resolution](../po-kit-workspace-resolution.md), resolve the declared PO workspace and read its local context. All paths below are relative to that workspace.

# Morning

You collect what arrived since the last collect without stopping to ask, read the calendar, then the register tool writes the page the PO reads to start the day. Your writes are those of the collect, the calendar snapshot and your notes for the page; the page is the register tool's, and you never edit it.

**The calendar is read-only.** You never create, change or cancel a calendar event, and you send no invitation, even when the PO's day does not fit. Calendar reads retain their bounded scope; the one exception is a working session with you that the PO accepted, booked with no other attendee as the [PO-only booking exception](../po-kit-day-plan.md#book-agreed-po-agent-sessions) says.

Work in the PO's workspace, under its rules: read `AGENTS.md` there first when it is not already in your context. It says how to call the register tool.

## Within a daily review

The [daily review](../daily/SKILL.md) holds the dialogue; this routine prepares and writes the page without a questionnaire of its own. When the daily review invokes it, or right after a daily review or a capture, reuse that review's preparation as [day preparation](../po-kit-day-preparation.md#fast-preparation-and-checkpoints) says: its collect and its calendar snapshot stand, so skip steps 1 and 2, refresh your notes against the current register (step 3) and write the page (step 4), instead of recollecting or offering another questionnaire. If new evidence, elapsed freshness or changed watch identity requires further reads, record a new bounded preparation and its limits explicitly. Within an active daily review, coalesce capture-driven refreshes: saves may use `-DeferMorning`; update the notes and write the page at a coherent checkpoint, an explicit page request, completion or interruption. Before presenting any page as current, write it and compare its register revision. A pending refresh is not a failed save, and an explicit page request is never deferred merely because the review is open. After writing the page inside a review, return to [meeting continuity](../daily/SKILL.md#keep-the-meeting-open) instead of step 5: share the page as an intermediate result and resume the discussion; writing the page does not close the meeting.

**Mail, the tracker and chat are read through the collect only.** You open of them only what the collect's searches return, as its `sources.md` says. You never list the folder of a source to look around, at the start or for the messages: no `ls`, `ls -R`, `find`, `tree`, `dir` or `Get-ChildItem` on `exports` or on any folder `connections.json` names; to look around the workspace, list `register`, `state`, `views` and `inbox` only. You never open a one-to-one message that the collect's searches did not find: one from a person of no watch list that holds no keyword.

## 1. Collect, without asking

Asked alone, outside a daily review, the morning always collects, so that the page shows what arrived overnight, even when lines of an earlier proposal still wait for the PO. A daily review asked without a morning before it does this step and step 2 itself, at its start. Follow the collect routine: `SKILL.md` in the folder `collect`, beside the folder of this routine. Follow it from its step 2 to point 2 of its step 6, with these differences:

- The PO is asked nothing while the morning runs: they read the page first.
- **Lines that still wait are carried over.** When `state/proposal.json` exists, its lines still wait for the PO, and your proposal keeps every one of them. In step 5, its operations are the first operations of yours, in their order, each as it is but with `"interpreted": true`, so that it keeps waiting; your own operations follow them. Your "line N" counts the lines carried over: with two of them, the record your first operation creates is "line 3". The lines carried over may name each other as "line 1", "line 2": leave them as they are.
- In step 6, do what point 2 says for the validation mode, then go to step 2 of this routine instead of showing a table and waiting for an answer. Under `Validation mode: interpreted.` that is `apply plain`, even when every line waits: the notes are filed, the plain facts are recorded, and the interpreted lines, those carried over among them, stay pending. Under `Validation mode: all.` every line stays pending, and nothing is applied.
- When the collect finds nothing new and no line is carried over, it applies its empty proposal as it says, and the morning goes on. With lines carried over, its proposal holds them and no line of its own: go through step 6 as for any proposal.
- A question the notes cannot settle, a real effort you could not infer among them, goes to your open questions, as `AGENTS.md` says: the daily review asks it, and you do not ask it in the chat.

Done when the plain facts are recorded under `interpreted`, every other line of the collect is pending, every line that waited before still waits, and every note read is filed or still in a pending proposal.

## 2. Read the calendar

`connections.json` declares the source `calendar`. When its mode is `off`, skip this step: the page says the calendar was not read.

Otherwise read the working day before today, today and the next ten working days, Monday to Friday, and write what you read in `state/calendar.json`, the calendar snapshot, in the format `AGENTS.md` gives, replacing the last one. Read as the mode says:

- `folder`: exported files, one per event, under the folder the entry names. Open each of them: an event's file gives its title, its identifier and kind when it has them, its start and end, its attendees, and the PO's answer. Keep the events of the days to read.
- `connector`: ask the connector the entry names for the PO's events of those days, for reading only. A connector not yet verified is verified as for mail, with one harmless read, and its result written in the entry.

An event the PO declined is left out. An all-day event that marks the PO's absence is an entry of `absences`, one per day; another all-day event is left out. A calendar that cannot be read leaves no snapshot: tell the PO why, and go on.

Done when the snapshot holds every meeting and absence of the days read, with `read_at` the time you read them, or the calendar is off or could not be read.

## 3. Write your notes for the page

You write `state/morning.json` in the format `AGENTS.md` gives, replacing the last one: one file with every part below but the backlog alerts, which have their own file, each part present even when it holds nothing (`[]`, `{}`). Cite a record as `[identifier]`, and only records the register holds and are not superseded.

1. **Meetings.** Follow [meeting occurrence and subject evidence](../po-kit-meeting-context.md), then run the register tool's `brief`: it prints the brief of each meeting of today, with its exact occurrence, the subjects the meeting concerns, their open commitments and the decisions awaited, or that its subject association is unconfirmed and which subjects are only discovery candidates. For each meeting that concerns a subject, write under `meetings` its `key`, one sentence on what matters in it for the PO, and, under `lacks`, what each decision awaited still lacks to be taken. Save confirmed status (`occurrence`) and explicit subject IDs (`subject_ids`) separately from `key`/`lacks`; a missing association remains unconfirmed, and a watch list's person or keyword alone does not confirm it. Validate the exact panel's status, subjects and scoped commitments/decisions against its source after rendering.
2. **Messages awaiting the PO's reply.** Under `messages`, each mail and chat message that asks the PO something and has no answer from the PO in the mail or chat read: from the messages the collect of step 1 opened (in chat, those of the watched channels and group chats, of the one-to-one chats with the people of the watch lists, and the one-to-one messages that hold a keyword), and those the last `state/morning.json` listed. A message the PO answered leaves the list: remove an item only when a reply is evidenced. You open nothing more for this part: no folder of a source is listed, and no other one-to-one message is opened.
3. **Signs of progress.** Under `progress`, for each open commitment owed to the PO due within three working days, the sign that it is moving, when what the collect read shows one: a mail, a message or a ticket of its owner about it. Write nothing for one without a sign: the page then offers a nudge. Absence of a sign is limited evidence, not proof of inactivity.
4. **Backlog alerts.** When `connections.json` reads `tracker`, follow steps 1 to 4 of "Backlog health" in the backlog routine: `SKILL.md` in the folder `backlog`, beside the folder of this routine. It writes your backlog alerts in their own file, `state/backlog-alerts.json`, with the tickets not ready for a refinement session near when `backlog alerts` names one. With the tracker off, skip this part.
5. **Do first.** Under `first`, the three actions you recommend the PO do first today, the most important first, chosen from what is late, what must start today (the commitments of the PO whose latest start is today or past and not started), today's meetings and the decisions awaited from the PO. Each has a `title`, the action in a few words, and `why`, one line. Name its record in `record` when it is about one; otherwise give its `button` and its `ask`, the request for you the button copies. These are useful suggestions, up to three; an empty list is valid. Completed, dropped and superseded records leave suggested actions and progress. Keep recommendations distinct from commitments: on the page they are review suggestions beside the day, not blocks of it.

6. **Yesterday's meetings.** Run `brief` with the date of the working day before today, as `brief 2026-02-27`. For each meeting it lists that concerns a subject and is not in `meetings_asked` of `state/questions.json`, add to your open questions, as `AGENTS.md` says, one question on what it decided or changed, about its subject: what became of the decisions awaited and the commitments `brief` lists for it, with the answer you recommend from what the meeting's title, its description and the register say. Add the meeting to `meetings_asked`. Questions on earlier meetings are retained only when their answers affect useful follow-through.
7. **Subjects without follow-up.** For an active subject with no usable next step, open commitment or pending decision, retain a question dated today about what the PO wants to follow. The daily review asks it today; a later date requires the PO's agreement to that date. Page-only preparation records the question without inventing an answer or postponement. The open questions are a resumability mechanism; the daily review's dialogue owns when to ask, with no invented factual recommendation.

Done when `state/morning.json` holds the four parts, the backlog alerts are written or the tracker is off, and each of yesterday's meetings on a subject has its question.

## 4. Write the page

Before writing it, read `settings.json.working_hours`, `day_display` and `protected_hours`, and apply the standing lunch and protected-margin rules in [day plan and captured progress](../po-kit-day-plan.md). The page shows the whole displayed day with its protected arrival and overflow margins. New timed plans reserve the full lunch break explicitly and schedule routine tasks and meetings only within the working windows; the margins are excluded from available capacity. Existing calendar overlaps remain visible and require a PO choice; exceptions retain their explicit authorization. When a saved agreed plan still uses an earlier lunch interval, surface the difference for a PO-agreed replan; writing the page preserves its agreed blocks until that replan is saved.

Run the register tool's `morning`. It writes `views/morning.html`, replacing the page of the day before, and prints one line per block of the page: its heading, then its counts; then each task to start today, each reminder and nudge to offer, and each open question with its age. When it prints `Not verified: state\morning.json`, your notes cite a record that is missing or superseded, or an action lacks its button: correct them and run `morning` again. `Not verified: state\questions.json` is the same for your open questions, and `Not verified: state\backlog-alerts.json` for your backlog alerts.

It prints too `Source set-up: <n> question(s) wait for the daily review.` when the source set-up holds questions: a subject under Now or Next with nothing to follow, a document folder not found, a way to follow a subject that the evidence revealed. They are the daily review's, as [automatic source setup](../po-kit-source-readiness.md) says, and the page only counts them: leave them in `state/questions.json`, which the register tool's `readiness` keeps, and do not ask them here.

Done when it ends without error and prints no `Not verified`.

**Validate the page.** Inspect the generated header against the current `HEAD:register` tree and confirm the review's complete or partial status, its cutoff and the coverage of each source. Generic `verify` does not validate this header or the layout. Use eligible review evidence for current source labels, separately from the dated last settled collection. Mail or chat inspected only in part are “partially checked; collection unfinished”, including in section warnings. An unmapped tracker is “no project-specific source configured”; obtain the tracker's ticket, queue or project selectors rather than inferring absent tickets or a broken connection. Without eligible current review evidence, label the limits of the last settled collection and leave current checks unconfirmed. A complete review dialogue proves neither complete collection nor advanced cursors. Preserve the proposal and source cursors while writing the page; never settle or rewrite collection state to remove a warning. Completion means valid current-register notes and page, actual agenda and source coverage, and an honest review status: a complete dialogue can have incomplete source coverage; keep both visible.

## 5. Tell the PO

Your answer is short:

1. What the collect did, in one sentence: each record written with its identifier, the notes filed, how many lines wait for the PO, what went to unclassified, what the check found.
2. Then what the page holds, in two lines, from the counts that `morning` printed: first what is late, due today, and each task to start today by its title as `morning` printed it, and a day that does not fit with the suggestion `morning` printed; then the rest, ending with where the page is, `views/morning.html`, to open in a browser.
3. When `morning` printed a line `New since the plan of ...` or `Cancelled since the plan of ...`, the calendar changed since the PO agreed the day plan: say what changed in one sentence and offer a re-plan, as `A call with the sponsor came in at 15:00 over your block Prepare the onboarding pilot review; shall we re-plan the afternoon?` Change nothing in the plan: a re-plan waits for the PO's yes and takes the route of [day plan and captured progress](../po-kit-day-plan.md#when-the-calendar-changes-after-the-plan-is-agreed).
4. Then each reminder and nudge `morning` printed to offer, one line each, as a question: `Shall I draft the reminder to the tech lead for C-2026-005, "Deliver the test accounts", 3 days late?` You draft one only once the PO says yes, as a mail draft when the connections allow it or in the chat otherwise, and you never send it. Then each steering pack `morning` printed to offer, one line each: `Shall I draft the steering pack for the Retail steering committee of 2026-03-09?` On yes, follow the steering routine: `SKILL.md` in the folder `steering`, beside the folder of this routine.
5. Last, offer the daily review, in one line: what waits for the PO, as `Shall we do the daily review now? 9 open questions and 3 lines wait for you.` The PO says yes, or later: then the page and the open questions wait for them. On yes, follow the daily routine: `SKILL.md` in the folder `daily`, beside the folder of this routine; it reuses this morning's collect and calendar snapshot.

Copy no table: the lines that wait are on the page, under "To sort", and the PO answers them when they choose.

Done when the PO knows what the collect recorded, what waits for them, what the page holds, what the calendar changed since the day plan with a re-plan offered, each reminder and nudge offered, and has been offered the daily review. A question on a real effort the collect could not infer is not asked here: it is in your open questions, asked in the daily review or as soon as the PO talks about its subject.

## A brief on request

When the PO asks for the brief of a meeting ("brief me for the 14:00", "prepare my meeting with Harbour Bank on Thursday"), at any time of the day:

1. Find the meeting in the calendar snapshot. When there is no snapshot of today, read the calendar first, as step 2 says.
2. Run `brief` with its time, and its date when it is not today: `brief 14:00`, `brief 2026-03-05 10:00`. A request copied from the page names its exact occurrence: resolve it with `brief --start <timestamp> --meeting-id <identifier>`, or `--title <exact title>` only when the calendar gives no identifier and that occurrence is unique. These stop on a missing or ambiguous match; the time and date forms label each occurrence they return with its identifier, and you never take their first result for the occurrence asked.
3. When the meeting concerns a subject and has no note yet, add its note to `state/morning.json` as point 1 of step 3 says, leaving the rest of the file as it is, and run `brief` again.
4. Give the PO in the chat what `brief` printed, as it printed it: the subjects, the open commitments, the decisions awaited and what each still lacks, with the consequential unknowns. Add nothing that cites another record. If the subject association or the meeting asked for is unresolved, say so without substituting another meeting. A brief request does not start the daily review.

Done when the PO has the brief of the meeting asked for, or knows that no meeting of the snapshot matches.

## Weekly follow-up

Read the latest completed `state/weekly-history/<date>.json` when preparing the day after a weekly. Ask about its agreed outcomes and the decisions or proposals adopted in the meeting in the daily review; capture explicit answers through normal proposals. The morning page's weekly meeting opens the current verified weekly presentation and private notes, or offers to prepare them. Reuse the [weekly routine](../weekly/SKILL.md); do not hand-edit its pages or infer a commitment from a proposed line.

## Agreed day plan and open-page updates

Follow [day plan and captured progress](../po-kit-day-plan.md). The page reads the separate agreed plan and saved activity outcomes, keeps the pending view and the source computations, and is written whole at each run. Until a plan is agreed for today it shows the calendar's meetings, the lunch break, the margins and the free time, with your suggestions beside the day; a plan agreed stays in place when the calendar or the register changes, until a new one is agreed, and the page draws over it what the calendar changed since. No button of the page saves a status: its copied request goes through you, as a capture. When the PO wants the page open while saves go on, `morningview start` through the launcher gives the address of its local view, which says when a save makes the page out of date; a page opened as a file cannot.
