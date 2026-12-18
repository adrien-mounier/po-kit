# Meeting occurrence and subject evidence

When capturing attendance/outcomes or preparing a meeting panel, use the exact occurrence's `start` and `title` in `state/morning.json.meetings`. Preserve the other notes under the shared operation lock and re-read/hash-check before writing. Merge a correction into its existing note with provenance; replaying unchanged evidence is a no-op.

Retain the native calendar event `id` when the source supplies it. Add that exact value as `meeting_id` to its note and `calendar_id` to an agreed meeting block when available. Identity includes the occurrence start: a recurring ID alone cannot carry scope or attendance to the next day. Existing start/title evidence remains usable only when unique. Identical titles/times, duplicate notes, missing invitations and changed event times require reconciliation; never select the first match or borrow another brief. Refreshing a report preserves the saved agreed plan.

Optional additions to each existing meeting note:

```json
{
  "start": "2026-11-27T15:00:00+07:00",
  "title": "AI Usages Review",
  "subject_ids": ["document-assistant"],
  "occurrence": {
    "status": "held",
    "source": "inbox/archive/2026/AI usages review notes.md",
    "confirmed_at": "2026-11-27T18:00:00+07:00"
  },
  "key": "Confirmed attendance and outputs; follow-through remains open.",
  "lacks": {}
}
```

Use `subject_ids` for the PO's explicit or already approved association, including multiple current subject IDs. `[]` means explicitly unassociated; omission means association unconfirmed. Keep inferred contact/title matches as discovery candidates pending confirmation; they do not establish subjects, participants or obligations for the panel. Watches govern permitted retrieval; expanding them is a separate decision. An explicit scope overrides discovery and weekly aggregation.

Only a native event ID in the PO's configured `weekly_meeting_ids` or explicitly confirmed `kind: weekly` identifies the PO portfolio weekly and authorises default Now/Next aggregation and PO weekly actions. A title containing `weekly`, `point hebdo`, configured `weekly_words`, AI or a team/project name does not. Other meetings with an omitted subject scope display an unconfirmed association and import no subject obligations. Exact preparation records already linked by the PO in an accepted meeting block remain separately labelled; a confirmed subject correction filters unrelated preparation without rewriting the plan.

The generator passes version-2 structured briefs, each with its own start/end/title/native ID and subject evidence. The renderer verifies each occurrence and scope independently, reads invitees only from that invitation, and derives open commitments/pending decisions only from the confirmed subject IDs and current register. It never reassigns HTML fragments by list position. Missing or ambiguous bindings show unavailable details without another meeting's people, notes, work or weekly controls.

Copied preparation requests retain the exact occurrence timestamp, title and native ID. Resolve them with `brief --start <timestamp> --meeting-id <native ID>`; use `--title <exact title>` instead only when native identity is unavailable and that occurrence is unique. These selectors stop on missing or ambiguous matches. The older time/date forms remain broad reads and label each returned occurrence with its native identity; never substitute their first result for the requested occurrence.

Use occurrence `status: held` only for confirmed attendance/held meeting evidence; it displays Done independently of linked commitments. `cancelled` and `not_attended` require explicit evidence. `scheduled` or `unknown`, or an omitted occurrence, remain scheduled. `source` and `confirmed_at` retain evidence provenance and confirmation time; a later capture time is not the original meeting date. Verify local source references from the workspace. Invitations, elapsed time, preparation notes and `meetings_asked` alone establish no attendance. Keep meeting blocks as `completion: none`; capture follow-through separately through normal register proposals.

After saving evidence, regenerate through the workspace's launcher. Check the exact panel's occurrence status, subjects, open commitments and pending decisions against the source and current register, including exclusion of unrelated obligations. Check the header revision and retained source limits. A prose snippet or a valid header alone does not verify meeting semantics. Invalid evidence is reported through the existing notes validation and must be repaired before sharing the page.
