# Automatic source setup and discovery

Used by collect, project creation/update, daily review and conversation capture. Resolve the PO workspace through [workspace resolution](po-kit-workspace-resolution.md) and run its register tool. Questions belong in the review conversation; the day page displays their count only.

Run `readiness refresh` before collect and after project creation/update. Day preparation refreshes it automatically. The plan derives approved watch scopes, seven-day catch-ups, adapter probes, document-workspace checks and Now/Next setup questions. Later projects retain discoveries without recurring setup reminders; their initialization checkpoint still runs. The tool never adds a watch entry by itself.

## Initialization checkpoint

After creating a project, and when an update changes its tracking scope, complete this checkpoint in the same conversation. Include exploratory/Later projects. Reuse answers already given and ask only the remaining questions, in a concise grouped message; unknown answers do not block recording the project.

- **Chat:** ask whether dedicated group chats or channels exist; identify their names, native chat/channel IDs or links. Confirm individual-chat tracking for each identified person and ask whether additional people should be followed.
- **Mail:** independently ask which people's exchanged mail to follow, whether dedicated threads already exist, and whether other correspondents should be included. Retain subject lines, links, conversation/message IDs and dates when supplied.
- **Tracking references:** ask for official project IDs/code names and the tracker's ticket numbers, queues and tracker projects; accept "none yet" as an answer; missing IDs do not prevent exploration.
- **Documents:** identify an existing dedicated working folder/library or create a local `documentation/` folder under the project's existing identity. Link the directory through project `links` and, for a project folder, its entry in `project_folders` of the settings. Verify local existence; a declared remote link alone proves neither folder identity nor access. Preserve document versions/provenance as sources arrive.
- **Follow-through:** retain the next step, its owner when known, and a review/meeting date only when the PO supplies or accepts it.

Show the exact access effect before applying confirmed watches. The current `people` field routes to both mail and chat individual chats; confirmation must cover both. `keywords` routes to the mail, the chat and, when they are connected, the documents, which no person searches. If the PO wants different people per source or only a particular mail thread, retain that narrower request in notes/links and state the adapter/schema limitation instead of widening it. Native thread IDs are source references, not supported executable selectors unless a validated adapter implements that scope. Keep existing register categories unchanged.

Apply confirmed supported entries through the register tool and run `readiness refresh`. Keep unanswered setup questions in `state/questions.json`, and known-but-unmapped references in project notes/links. Conclude with configured scope, unresolved setup, and actual collection mode. Initialization is complete when the checkpoint has been discussed and each item is configured, explicitly absent/deferred, or retained as a question; complete configuration is a separate claim.

## Collection mode and document checks

For chat watches, use [discovery and incremental collection](po-kit-chat-retrieval.md) during initialization and each collect/review. Discover across metadata dates once per new watch; retain native mappings and resumable discovery state. Later reads use the last successful message-collection cutoff. A person without a current conversation remains watched for incremental discovery; a pagination cap never proves absence.

Each `daily` review invocation prepares bounded collection of the configured sources and refreshes the agenda through day preparation. Report actual successful/partial/skipped reads and settled cutoffs. Invocation-driven collection is automation; it does not require a scheduler. Independently scheduled checks remain a separate capability.

The readiness plan's `documentation` section checks the declared local directory links and the `documentation/` folder of each project folder tied to every active project. Missing/unmapped/unverified document workspaces become due setup questions for Now/Next projects; Later projects expose the status during initialization or a requested review. A ready local folder proves its existence only. Source contents, remote access and approval to promote evidence remain separate.

For each `probes_needed` entry, inspect the named connector's parameters and test that specific bounded search in its approved scope. Save actual evidence, which names no item the search found, with `readiness capability <proof.json>`:

```json
{"source":"chat","capability":"chat_keyword","identity":"from the plan",
 "status":"unsupported",
 "evidence":"The connector lists conversations but has no matched-message keyword search."}
```

Results are `supported`, `unsupported` or `unavailable`. Supported proofs require `bounded: true`; a keyword search of the chat or of the documents also requires `matched_only: true`, as it shows nothing but what matches. Test mail by person/keyword, documents by keyword since a time, tracker by each needed tracker project/ticket/queue selector plus updates/articles, and chat by watched person, named channel/group or matched-message keyword. Health and calendar/self-chat probes prove none of these. Tests occur on first needed use and after configuration changes. Record adapter/API changes in `connections.json.connection_revision`. Retry unavailable searches on a later collect when usable; unsupported ones remain skipped. If a previously supported query fails, record unavailable and retain its cursor. Only `ready` scopes may be searched. For unavailable chat keyword search, never open nonmatching messages as a fallback. Approved individual-chat initialization may discover metadata across dates through the chat discovery route; subsequent collection remains bounded. A source in `folder` mode needs no probe: the kit searches its exported files itself, matched files only, so its scopes are `ready` at once.

During each collect, project conversation, review and meaningful conversation capture, discover follow-up identifiers in evidence already permitted: PO notes/statements, project-associated calendar attendees, watched mail/chat and followed tracker updates. Propose relevant people, project names/code names, ticket numbers/tracker projects/queues and named channels/groups. Preserve ambiguity and confidentiality; discovery does not expand access.

Save an array and run `readiness suggest <suggestions.json>`:

```json
[{"about":"sample-checkout-service","field":"tracker_tickets","value":"4512",
  "reason":"The permitted note explicitly associates this ticket with the subject.",
  "source":{"where":"inbox/fixture-note.md","read_on":"2026-11-18"}}]
```

Fields are `people`, `keywords`, `tracker_projects`, `tracker_tickets`, `tracker_queues`, `chat_channels`. Preserve native identifiers/dates when known. A thin project starts with proposed title/code-name keywords and known people; unknown tickets remain unknown. Show the exact addition, evidence and access effect during initialization or the next daily review. Adding a person permits exchanged mail and the full one-to-one chat conversation with that person in the bounded interval. Adding a keyword that is a common word, as "budget", opens private mail and documents too: say so and propose a narrower one, as "onboarding budget". Wait for confirmation before proposing the register update.

Apply confirmed additions through proposal/preview/apply, retaining all existing watch fields and unrelated pending work. Acceptance is detected from applied records; no readiness command applies a watch list. `readiness reject <readiness_id>` retains rejection, preventing repeat offers. `readiness defer <readiness_id>` postpones an unknown gap seven days. Preserve unrelated questions and discuss useful due questions one at a time; a report does not conduct this dialogue.

Each scope plan gives its exact `field`, `value`, `query_from` and `query_through`. A new/re-enabled entry begins seven days before application even if the old source cursor is newer. Later reads start at its own settled cutoff. Search only that entry, follow every metadata page in its interval and state unsupported edit/delete coverage. Save matched metadata with native `id`, `when`, exact `where` and this entry's `scope` ID.

Run `select <source> <matches.json> <scope-id> -Now <cutoff>`. Read returned `selected` bodies only. Copy its `scope_read` unchanged into the envelope's `scope_reads` array. `sources_not_covered` identifies the sources off or failed, of which you opened nothing. An item selected and never opened, as when its source failed in between, is not read: leave the receipt of its scope out, and the next collect offers it again. A source read in part keeps the receipts of what you did open and stays out of that list: the register tool knows which scopes have none. Global `sources_read` remains for notes or legacy sources with no scoped watches. Never advance a global cursor as scoped coverage.

Keep the total `per_source_cap` across all scope batches; one scope batch per source per collect is a simple option. Pending/capped scopes persist across sessions. Successfully processed native version IDs deduplicate overlaps; legacy reads without stored IDs may require semantic reconciliation with existing records. A new version is a new candidate. Only successful whole-collection settlement persists scope cutoffs/processed IDs. Failed, rejected or unrelated selective apply leaves them unchanged. New generations/connection identities invalidate old receipts.

Complete coverage requires actual bounded enumeration and settled cursors for every required scope; skipped/unmapped entries stay visible. Tests prove local semantics, not connector completeness. This workflow activates no schedule, outbound communication or source-system mutation.
