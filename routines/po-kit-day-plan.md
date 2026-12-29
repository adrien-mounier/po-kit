# Agreed day plan and captured progress

Start these commands through the workspace's launcher, `tools/po.py`, as `AGENTS.md` says, from any folder. Its operation lock and saved-update receipts govern the workspace. Never edit generated `views/morning.html`, `state/day-plan.json` or `state/day-progress.json` directly.

## Agree the day during the review

Read `settings.json.working_hours` before every initial proposal or replan. The PO's standing lunch break is the gap between two working windows; the working windows exclude it. Show the full lunch interval as a separate break and place tasks outside it. If a calendar meeting overlaps lunch, surface the conflict and obtain the PO's attendance or rescheduling choice; retain the invitation unchanged. A shorter lunch requires an explicit PO exception for that day. When `installquestions` says the PO has not given their working hours, say with each proposal which hours you assume, as "I assume 09:00 to 18:00"; when the PO corrects them, run `installquestions answered working_hours 09:00-12:30 13:30-18:00` with theirs, which writes the settings, and propose the day again.

Read `settings.json.day_display` for the visible day and `protected_hours` for its margins: an `arrival` margin at the start of the day and an `overflow` margin at its end, for optional unfinished work or housekeeping. **Work is planned in the working windows less the margins**: with 09:00 to 18:00 and an hour kept at each end, from 10:00 to 17:00. These margins contribute no available workload capacity and receive no routine task or meeting proposals. A real meeting that falls in a margin stays in the plan at its times; preserve existing agreements, surface their overlaps, and resolve them with the PO. An exceptional agreed task requires `protected_time_exception` containing the PO's dated authorization and reason; planned after-hours work requires an explicit emergency exception. A status update or voluntary housekeeping does not authorize future routine scheduling in a margin.

Keep the PO's personal day separate from team delivery capacity. The renderer can show eligible calendar meetings without an agreed plan; missing or stale calendar evidence is visible, and no previous day's tasks or meetings are carried forward automatically.

Prepare an agent-owned working JSON file with `date`, `start` and `end` from `day_display` and ordered `blocks`. Each block has a stable `id`, `kind` (`task`, `meeting`, `break`, `buffer`), `start`, `end`, `title`, optional `why`/`detail` and existing `record_ids`. Tasks specify `completion` and `success`, the exact condition for that block to be complete. Reserve lunch and explicit buffers: every plan holds a buffer, and a break when the working day is longer than six hours; leave genuinely unallocated time visible rather than inventing tasks.

- `completion: activity`: a chase, drafting session or other bounded activity. Its progress is captured separately; completing it never fulfils a linked commitment.
- `completion: records`: the block fulfils every listed complete commitment owned by the PO. A bundle remains partly done until all are done in the committed register. Dropped, superseded or missing records require review; they do not become Done.
- A task's `title` goes in the PO's calendar, where colleagues may read it: name the activity and its project as the PO would say them aloud in front of anyone, as `Prepare the onboarding pilot review`. What is about a person or confidential goes in `detail`, which stays in this workspace. `dayplan preview` refuses a password in a title.
- Meetings, breaks and buffers use `completion: none`. A meeting's `calendar_key` is the exact snapshot `start` timestamp plus `|` plus `title`; its times must match a calendar snapshot read for this day. Follow [meeting occurrence and project evidence](po-kit-meeting-context.md) to display confirmed attendance independently of linked fulfilment. Calendar invitations do not establish outcomes.

Run `dayplan preview <working-file>`. It returns the normalised candidate, `candidate_hash`, `expected_plan` and any block IDs whose changed scope would stop reusing their prior progress. Show the exact timed plan in the active daily-review dialogue. The PO's acceptance authorises saving that exact plan; merely starting a review or accepting a layout does not agree operational task times.

After that acceptance, run `dayplan agree <working-file> --candidate <candidate_hash> --expected-plan <expected_plan> --source <dated-agreement-reference>`. If either plan changed, preview again and resolve the precise difference. Use a real linked agreement source from the PO conversation or meeting notes. Plan changes are saved as scoped commits with immutable dated history, without applying the operational proposal or settling collection cursors.

For replanning, read the calendar again into the calendar snapshot first, then retain stable IDs for unchanged activities and preserve completed work, meetings, lunch and buffers. Preview changes and agree them with the PO. Captures never move remaining blocks. Moving the same activity preserves its progress; changing its completion scope does not silently reuse an old Done result.

## When the calendar changes after the plan is agreed

The agreed plan never follows a meeting by itself; it follows only [what you booked](#book-the-agreed-day). The plan keeps which meetings the snapshot held for the day when the PO agreed it. When `morning` writes the page from a calendar snapshot read today, it sets the snapshot against the plan: a meeting that came in after the agreement is drawn in its slot with "New since your plan of 09:10", the time the plan was agreed, and the block it overlaps is drawn as overlapping; a meeting the plan holds that the calendar no longer has is drawn as cancelled, its time freed. A meeting the PO left out of the plan when agreeing it is drawn as skipped, and what you booked is no meeting. `morning` then prints one line per change, `New since the plan of 09:10: ...` or `Cancelled since the plan of 09:10: ...`, and last `Offer the PO a re-plan ...`. None of it changes the plan.

- **Offer a re-plan in one sentence, once per change.** When `morning` prints these lines, whether you ran it or the launcher did after a save (a morning, a capture, a daily review), say what changed in one sentence and offer to re-plan, as: "A call with the sponsor came in at 15:00 over your block Prepare the onboarding pilot review; shall we re-plan the afternoon?" or "The architecture review at 11:00 was cancelled; shall we re-plan the time it frees?" Then go on with what the PO asked. Offer it once per change in a conversation: when the PO says no, do not offer it again for that change in that conversation, even when `morning` prints it again after a save; offer only for a change not yet offered. The page's **Re-plan with the agent** button gives the PO the same request to paste.
- **No re-plan without the PO.** A PO who says no, or does not answer, keeps the plan; the page shows the change over it until a new plan is agreed. Never preview a re-plan as agreed, and never agree one the PO has not accepted.
- **A re-plan takes the route above**: stable block IDs, completed work kept, a preview, then the PO's agreement. Move, shorten or drop blocks. A new meeting the PO attends becomes a meeting block with the snapshot's `calendar_key`.
- **A meeting the PO does not attend stays in the plan, skipped.** Keep its block, its ID and its times, and add `"skipped": true`: the blocks that take its time may overlap it, and the page draws it as skipped. Only a meeting is skipped. Once the PO has declined it, the calendar no longer has it, and the next re-plan keeps its skipped block all the same.
- **The PO answers for their meetings.** You never accept, decline, move or cancel a meeting with other people. When the PO skips one, remind them to answer it in their calendar themselves.

## Book the agreed day

`dayplan agree` ends with what `bookings` prints, and `bookings` prints it again at any time: the one question that asks the PO's permission, the work blocks to create in their calendar, those to look for first, and after a new plan the events to open, then to move or delete. Do what it prints, then go on with what the PO asked. The yes to a plan covers its work blocks, for the PO alone, and nothing else: lunch and buffers stay out, and a meeting with other people takes a yes of its own, through `invitation`.

- **Act on an event only when `bookings` names it.** Any other is the PO's own, even at the title and times of a block.
- **One creation per block.** Open the event by the identifier the calendar gave, then run the line `bookings` printed for its block. A creation without a clear answer may have worked: run `bookings`, which has you read the calendar again and looks for the event there before anything is created again.
- **Hand back what the calendar holds, word for word**: its title, its start and its end, how many other people are in it and whether it repeats, even when it is not what you expected. Leave out only the quotation marks, dollar signs and backquotes of a title, which no command line carries. From that, `bookings` says whether the event is the one booked, moves, goes, stays, or needs a question to the PO, asked once.
- **The PO's own change to one of these events wins.** The plan takes the times of one they moved, once the calendar is read again: give the PO the line `bookings` or `morning` prints, with the re-plan it offers. One they deleted is not booked again: ask whether the session is dropped. `dayplan preview` takes in what they moved: give the PO the lines of `tell_the_po` with the plan, and settle `moved_in_the_calendar` before they agree.
- **Tell the PO in one line** what is booked, what is not and why, as `bookings` gives it once nothing is left.
- **A session agreed for a later day**, as the preparation of a weekly, goes in no plan yet: `bookings session "<title>" 2026-03-04T14:00 2026-03-04T15:00` keeps it and says how to book it. On its day, `dayplan preview` names it under `agreed_ahead`. `bookings drop <session>` once the PO drops it.
- **The margins, once.** When nothing is left to book, `bookings` may ask whether to block the start and the end of the day too, with two private events that repeat from Monday to Friday: put its question in the same message, and record the answer with `bookings hours yes` or `bookings hours no`. After a change of the PO's hours, run `bookings`: it asks whether these events follow. A day taken out of them, as by a PO who works other days, or another hour, is the PO's to set in their calendar, and stays as they put it. One they deleted comes back on their word alone: `bookings again start-of-day`, or `end-of-day`.

The permission is asked on one day. Left without an answer, it waits until the PO speaks of their calendar: then run `bookings yes` or `bookings no`, which they may say on any day. After a no, `bookings` names what still stands there and has you ask once whether to take it out: `bookings remove` on their yes. A booking keeps time; it proves no attendance nor work done, and starts nothing by itself.

## Capture during the day

After retrieving affected records and the current `dayplan show`, use the normal proposal → preview → scoped `apply preserve` workflow for actual commitment fulfilment, decisions and source observations. The launcher verifies the save. During a daily review use `-DeferMorning` and reconcile morning notes/page at a coherent checkpoint, explicit page request or closure; state saved versus refresh-pending. Outside a review retain immediate refresh. Rendering reconciles meeting inputs, Pending, notes and coverage with the saved register; a refresh-pending page must not be presented as current.

For explicit progress of an `activity` block, prepare an events-only working file:

```json
{
  "events": [{
    "event_id": "native-event-or-conversation-fact-block-id",
    "block_id": "existing-block-id",
    "status": "done",
    "note": "The actual outcome, including anything still pending.",
    "source": "A dated source reference verified from the workspace.",
    "at": "2026-11-25T11:30:00+07:00"
  }]
}
```

Permitted statuses: `open`, `in_progress`, `blocked`, `done`. Capture only explicit actual evidence dated for this day's plan. A reported completed chase or started deck may be captured within the existing PO authority without a redundant save question. Ambiguous completion stays open or becomes an explicit question. Planned duration and elapsed clock time never establish actual effort or task completion.

Retrieve `plan_hash` and `progress_hash` from `dayplan show`, then run `dayplan progress <working-file> --expected-plan <plan_hash> --expected-progress <progress_hash>`. Stable event IDs make repeat capture a no-op; conflicting reused IDs are rejected, and corrections use a new event ID with provenance. This scoped save never edits linked register commitments. Report saved activity IDs alongside applied operational IDs and outstanding capture steps. If one save succeeded and another failed, say so exactly; do not claim the whole capture failed or repeat an already saved record update.

## View and recovery

`morning` atomically regenerates the file. `morningview start` explicitly starts the local loopback view and returns its URL; `morningview status` returns the current URL and `morningview stop` stops only that verified runner. It reads generated views and save receipts only. It neither schedules work nor collects sources. A page opened as a file shows its saved snapshot and explains that live checks need the local view.

While the local page is open, it polls the saved/view receipts. New saved outcomes do not alter the currently read task content until **Refresh view**, which preserves the selected task, tab and agreed times. Source freshness warnings remain separate from saved-update feedback.

- **Saved**: a verified saved state is reflected in the displayed snapshot.
- **Update failed**: the operation failed and no committed/working plan or register change was detected. **Copy retry request** goes to the agent's normal capture path; it never blindly repeats an apply.
- **Saved, view behind**: a save succeeded but the open snapshot or renderer is behind. Refresh loads an already generated snapshot. If generation failed, **Copy refresh request** asks the agent to correct and regenerate it without reapplying saved outcomes.
- **Update needs verification**: partial/dirty state, missing completion receipt or another unfinished step must be inspected before retrying. Never describe it as “nothing saved”.

The copy buttons do not save statuses. Their confirmation explicitly says that. Verify the full capture on genuine eligible evidence before claiming live business acceptance; isolated fixture tests prove implementation behaviour, not current source completeness or completion of a real task.
