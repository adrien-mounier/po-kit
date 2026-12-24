# Agreed day plan and captured progress

Start these commands through the workspace's launcher, `tools/po.py`, as `AGENTS.md` says, from any folder. Its operation lock and saved-update receipts govern the workspace. Never edit generated `views/morning.html`, `state/day-plan.json` or `state/day-progress.json` directly.

## Agree the day during the review

Read `settings.json.working_hours` before every initial proposal or replan. The PO's standing lunch break is the gap between two working windows; the working windows exclude it. Show the full lunch interval as a separate break and place tasks outside it. If a calendar meeting overlaps lunch, surface the conflict and obtain the PO's attendance or rescheduling choice; retain the invitation unchanged. A shorter lunch requires an explicit PO exception for that day. When `installquestions` says the PO has not given their working hours, say with each proposal which hours you assume, as "I assume 09:00 to 18:00"; when the PO corrects them, run `installquestions answered working_hours 09:00-12:30 13:30-18:00` with theirs, which writes the settings, and propose the day again.

Read `settings.json.day_display` for the visible day and `protected_hours` for its margins: an `arrival` margin at the start of the day and an `overflow` margin at its end, for optional unfinished work or housekeeping. **Work is planned in the working windows less the margins**: with 09:00 to 18:00 and an hour kept at each end, from 10:00 to 17:00. These margins contribute no available workload capacity and receive no routine task or meeting proposals. A real meeting that falls in a margin stays in the plan at its times; preserve existing agreements, surface their overlaps, and resolve them with the PO. An exceptional agreed task requires `protected_time_exception` containing the PO's dated authorization and reason; planned after-hours work requires an explicit emergency exception. A status update or voluntary housekeeping does not authorize future routine scheduling in a margin.

Keep the PO's personal day separate from team delivery capacity. The renderer can show eligible calendar meetings without an agreed plan; missing or stale calendar evidence is visible, and no previous day's tasks or meetings are carried forward automatically.

Prepare an agent-owned working JSON file with `date`, `start` and `end` from `day_display` and ordered `blocks`. Each block has a stable `id`, `kind` (`task`, `meeting`, `break`, `buffer`), `start`, `end`, `title`, optional `why`/`detail` and existing `record_ids`. Tasks specify `completion` and `success`, the exact condition for that block to be complete. Reserve lunch and explicit buffers; leave genuinely unallocated time visible rather than inventing tasks.

- `completion: activity`: a chase, drafting session or other bounded activity. Its progress is captured separately; completing it never fulfils a linked commitment.
- `completion: records`: the block fulfils every listed complete commitment owned by the PO. A bundle remains partly done until all are done in the committed register. Dropped, superseded or missing records require review; they do not become Done.
- Meetings, breaks and buffers use `completion: none`. A meeting's `calendar_key` is the exact snapshot `start` timestamp plus `|` plus `title`; its times must match a calendar snapshot read for this day. Follow [meeting occurrence and subject evidence](po-kit-meeting-context.md) to display confirmed attendance independently of linked fulfilment. Calendar invitations do not establish outcomes.

Run `dayplan preview <working-file>`. It returns the normalised candidate, `candidate_hash`, `expected_plan` and any block IDs whose changed scope would stop reusing their prior progress. Show the exact timed plan in the active daily-review dialogue. The PO's acceptance authorises saving that exact plan; merely starting a review or accepting a layout does not agree operational task times.

After that acceptance, run `dayplan agree <working-file> --candidate <candidate_hash> --expected-plan <expected_plan> --source <dated-agreement-reference>`. If either plan changed, preview again and resolve the precise difference. Use a real linked agreement source from the PO conversation or meeting notes. Plan changes are saved as scoped commits with immutable dated history, without applying the operational proposal or settling collection cursors.

For replanning, retain stable IDs for unchanged activities and preserve completed work, meetings, lunch and buffers. Preview changes and agree them with the PO. Captures never move remaining blocks. Moving the same activity preserves its progress; changing its completion scope does not silently reuse an old Done result.

## When the calendar changes after the plan is agreed

The agreed plan never follows the calendar by itself. The plan keeps which meetings the snapshot held for the day when the PO agreed it. When `morning` writes the page from a calendar snapshot read today, it sets the snapshot against the plan: a meeting that came in after the agreement is drawn in its slot with "New since your plan of 09:10", the time the plan was agreed, and the block it overlaps is drawn as overlapping; a meeting the plan holds that the calendar no longer has is drawn as cancelled, its time freed. A meeting the PO left out of the plan when agreeing it is drawn as skipped, and the PO-only session you booked for a block, at its exact title and times, is that block. `morning` then prints one line per change, `New since the plan of 09:10: ...` or `Cancelled since the plan of 09:10: ...`, and last `Offer the PO a re-plan ...`. None of it changes the plan.

- **Offer a re-plan in one sentence, once per change.** When `morning` prints these lines, whether you ran it or the launcher did after a save (a morning, a capture, a daily review), say what changed in one sentence and offer to re-plan, as: "A call with the sponsor came in at 15:00 over your block Prepare the onboarding pilot review; shall we re-plan the afternoon?" or "The architecture review at 11:00 was cancelled; shall we re-plan the time it frees?" Then go on with what the PO asked. Offer it once per change in a conversation: when the PO says no, do not offer it again for that change in that conversation, even when `morning` prints it again after a save; offer only for a change not yet offered. The page's **Re-plan with the agent** button gives the PO the same request to paste.
- **No re-plan without the PO.** A PO who says no, or does not answer, keeps the plan; the page shows the change over it until a new plan is agreed. Never preview a re-plan as agreed, and never agree one the PO has not accepted.
- **A re-plan takes the route above**: stable block IDs, completed work kept, a preview, then the PO's agreement. Move, shorten or drop blocks. A new meeting the PO attends becomes a meeting block with the snapshot's `calendar_key`.
- **A meeting the PO does not attend stays in the plan, skipped.** Keep its block, its ID and its times, and add `"skipped": true`: the blocks that take its time may overlap it, and the page draws it as skipped. Only a meeting is skipped. Once the PO has declined it, the calendar no longer has it, and the next re-plan keeps its skipped block all the same.
- **The calendar stays read-only for meetings with other people.** You never accept, decline, move or cancel a meeting with other people. When the PO skips one, remind them to answer it in their calendar themselves. The PO-only sessions you booked follow the booking rules below.

## Book agreed PO-agent sessions

When the PO accepts the exact date and time of a working session with the agent, book it in the PO's calendar as an appointment with no other attendee. Examples include governance analysis, weekly preparation and end-of-day review/capture. The agreement is the authorization; no second booking approval is required. Suggested times remain proposals until accepted. Book working sessions, rather than every task, lunch or buffer.

Book through the agent's own calendar connection, as `connections.json.calendar` declares it. Before creating, read the bounded date, follow every page and reuse a matching PO-only appointment instead of creating a duplicate. Create it with the exact agreed title, date, time and time zone, then read it back. Keep the accepted title, date/time, timezone, purpose and the calendar's own event reference in a booking receipt. Appointments have no other attendees and no online meeting. When the connection cannot write the calendar, say so and leave the session unbooked. Report saved versus pending bookings independently of saved plan/register status.

After an agreed replan, reconcile its previously booked appointment before creating another. If the connection cannot safely update it or a create result is uncertain, retain the pending reconciliation and check the calendar before retrying. Calendar invitations involving anyone else, unrelated calendar edits and outbound messages retain their normal approval route. Booking proves reserved time, not attendance, task completion or a background trigger that starts the agent.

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
