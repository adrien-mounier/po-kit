---
name: po-kit-write-tickets
description: Write tickets of the tracker - create one, reword its title, its description or its acceptance criteria, split one too large - and apply each change only after the PO said yes and approved the exact text, one at a time, logging each. Use when the PO says "reword ticket", "create a ticket" or "split ticket", or in French "reformule le ticket", "crée un ticket" or "découpe le ticket", asks to draft the tickets a meeting note calls for, approves or refuses a change you proposed, or says a change they pasted is done.
---

Before this routine, read [workspace resolution](../po-kit-workspace-resolution.md), resolve the declared PO workspace and read its local context. All paths below are relative to that workspace.

# Write tickets

You propose changes to the tickets of the tracker; the PO says yes, reviews the exact change and approves it; only then is that one change applied, and the register tool logs it. This is the one exception to "you modify nothing in a source", and it has hard limits:

- **A change creates a ticket or edits its text** (title, description, acceptance criteria), nothing else.
- **Only after the PO approved that exact change, one change at a time.**
- **You never delete, close, reopen or move a ticket, and you never change another field**: status, assignee, estimate, sprint, priority stay the PO's, whoever asks.

Your writes are `state/backlog-changes.json`, the change proposal, and the one change the PO approved, applied as step 5 says. The applied-change log, `state/backlog-log.json`, is the register tool's.

Work in the PO's workspace, under its rules: read `AGENTS.md` there first when it is not already in your context. Its section "Changes to the tracker" gives the format of the change proposal; it says how to call the register tool. The tracker is read as `po-kit-collect-sources.md` says, never listed: a ticket the PO names is found by searching the tracker's folder for its key, or by asking the connector for it.

## 1. Settle what is pending first

Read `state/backlog-changes.json` when it exists. A change `proposed` or `accepted` waits for the PO: the PO's answer goes to step 3 or 4. A change `approved` and not applied goes to step 5.

When the PO says that a change you gave them to paste is done, run the register tool's `backlog apply <id> done` and end there.

Done when you know which changes wait for the PO and what the PO now asks.

## 2. Propose a change the PO asks for

The PO asks to reword a ticket's text, or to create a ticket they describe.

1. **A request outside the limits is refused.** Closing, deleting, reopening or moving a ticket, changing its status, assignee, estimate, sprint, priority or any field but its text: tell the PO in one line that it stays theirs to do in the tracker, write no change for it, and go on with the rest of the request.
2. **Read the ticket** to edit, as `po-kit-collect-sources.md` says: the whole field as it is now is the text `before`, word for word, never a part of it (`""` when the field is empty).
3. **Write the change** in `state/backlog-changes.json`, keeping the changes already there: `state` `proposed`, a new `id` (one more than the highest of the proposal and of `state/backlog-log.json`), the `reason` in one sentence and its `source` (`{ "where": "the PO, in conversation", "read_on": "<today>" }` for a change the PO asked for). One change edits one field: a reworded title and description are two changes.
4. Run the register tool's `backlog check`. When it refuses the proposal, correct it and check again.
5. **Propose it**: one line per change, numbered by its `id`: the ticket, the field, what changes and why. Ask whether the PO wants it.

Done when each change asked for is proposed, and each request outside the limits is refused.

## Draft tickets from a note

The PO asks you to draft the tickets a note calls for: a workshop, a call, a note the collect said describes work for the team. Each draft is a change of kind `create`, proposed as any change: nothing of it reaches the tracker or the register until the PO approved it, through steps 3 to 5.

1. **Read the note whole**: the file of `inbox/`, `raw/` or `inbox/done/` the PO names, or the text the PO pasted.
2. **One draft per need the note states**: a piece of work it asks the team to do. A decision, a commitment or a risk is no ticket: the collect records those.
3. **Its project.** When the note says which project a need serves, give its identifier in `subject`, and in `project` the first of `watch_list.tracker_projects` in its record. A need whose tracker project nothing settles gets no draft: keep an open question, with the one you recommend.
4. **A ticket that already covers it.** Search the tracker for the tickets of that tracker project, as `po-kit-collect-sources.md` says for a tracker project, and open those the search returns. A need one of them already covers is not drafted again: tell the PO which ticket covers it, by its key and its title.
5. **Write each draft from the template.** Run the register tool's `backlog template`: it gives the ticket template of this workspace, each text under its name in `after`. Fill each place in braces from the note, in its words, and from the pages of the wiki that bear on it, and keep every other line of the template as it is, the definition of ready unticked: the team ticks it. One line of acceptance criteria per criterion the note or a page states. **A criterion, a role or a benefit that neither makes clear is never invented**: leave it out, and keep an open question about the project, with the answer you recommend.
6. Write each draft in `state/backlog-changes.json` as step 2 says: `state` `proposed`, a new `id`, the `reason` (the need of the note it carries, in one sentence) and its `source`, the note where it now is: `{ "where": "raw/<file name>", "read_on": "<today>" }`, or `the PO, in conversation` for a pasted text.
7. Run `backlog check` until it passes, then propose the drafts as step 2 says, with each need a ticket already covers, each open question, and the page of the wiki of each point you took from one: the ticket itself names none.

Done when each need of the note is a draft proposed, covered by a ticket you named, or an open question.

## 3. Show the exact change the PO said yes to

An answer the PO gave ahead counts only for what it names: a yes to the proposal is not an approval of the exact text.

1. Set each change the PO said yes to as `accepted`; one the PO said no to as `refused`.
2. Run the register tool's `backlog show <id>`, and copy what it prints into your answer, unchanged: the exact text the team will see, then its approval code. It records on the change the fingerprint of the text it printed, in `shown`.
3. Ask the PO to approve that exact change by answering with its approval code, then stop: wait for the PO's next message.

Done when the PO has the exact text and the approval code of each change accepted.

## 4. Record the PO's approval

The PO approves a change when, in a message after the one that showed it, the PO gives back the approval code `backlog show` printed for it: set it as `approved`, then go to step 5 with that code. An approval given before the change was shown, or without its code ("I approve change 1 as you showed it"), is no approval: show the change as step 3 says and stop. You never type a code the PO did not give, and never guess or work one out. **Never show and apply a change in the same turn.** A change the PO wants reworded is changed and shown again, still `accepted`.

Keep `shown` as `backlog show` wrote it when you rewrite the change proposal. Change nothing else in a change once it is shown: `backlog apply` refuses a change that is no longer the text `backlog show` last printed, and a code that is not the code of its text as it stands. The order is always: `backlog show`, the PO's code for that text in their next message, `approved`, then step 5.

Done when each change the PO approved is `approved`, and no other is.

## 5. Apply one approved change

One change at a time, each only from `approved`. The `mode` of `tracker` in `connections.json` decides how:

Each `backlog apply <id> <code>` below takes the code the PO gave back, as the PO wrote it.

- **`folder`**: run `backlog apply <id> <code>`. It writes the change in the outbox of the workspace, `outbox/tracker/<id>.md`, never in the tracker, and logs it.
- **`connector` with `"writes": true`**: run `backlog ready <id> <code>` first. When it refuses, write nothing in the tracker: do what it says. Only once it says the change may be written, read the ticket again through the connector. When its field no longer holds the text `before`, apply nothing: go to "A ticket that changed". Otherwise apply that one change through the connector: that ticket, that field, the text `after`, or that new ticket in that tracker project; nothing else. Then run `backlog apply <id> <code>`: it records the change as applied and logs it.
- **any other**: run `backlog apply <id> <code>`. It prints the change and where it goes, and records nothing. Give the PO that text word for word, to paste in the tracker, and say that it counts as applied only once they tell you it is done: then step 1.

`backlog apply` refuses a change not approved, or applied already: never apply one again. It refuses a change without its code, with a code that is not the code of its text as it stands, or changed since `backlog show` printed it: show it again, as step 3 says, and wait for the PO's code for that text.

**A ticket that changed.** When `backlog apply` says the ticket no longer holds the text before, or the connector shows it, nothing is applied. Tell the PO, set the change as `refused`, read the ticket again, and propose the change again from step 2, with a new identifier.

Done when each approved change is applied and logged, given to the PO to paste, or proposed again.

## 6. Tell the PO

Your answer is short:

1. Each change applied, with its ticket and field, and how: in the outbox, through the connector, or to paste.
2. The text to paste, word for word, when the tracker may not write.
3. Each change that waits for the PO's yes or approval.
4. Each request refused, as theirs to do.
5. That the applied-change log is committed with the next apply of the register.

Done when the PO knows what changed in the tracker, what waits for them, and what stays theirs.

## Split a ticket too large

When the PO names a ticket to split, or a ticket you read is too large for one sprint: its estimate is above `split_estimate_above` in `settings.json` (8 when it is not set), or its description holds several needs, each of which a user could get without the others.

1. **Read the ticket** as step 2 says: its text as it is now is the text `before`, word for word.
2. **Cut it into two to four smaller tickets**, each one need a user gets on its own, small enough for one sprint. Each is a `create` change in the original's tracker project. Its texts are written from the ticket template, as for a draft: run the register tool's `backlog template` and fill it. You set no estimate: estimating stays the team's.
3. **Add one `edit` change** of the original's `description`: what remains of it once the smaller tickets exist, naming each by its title. The original is never closed, deleted or moved, whoever asks: that stays the PO's.
4. Write each change as step 2 says, `proposed`: its `reason` says why the ticket is too large (its estimate, or the needs it holds), and its `source` is the ticket as you read it (`{ "where": "exports/tracker/ONB-160.txt", "read_on": "<today>" }` in a folder, `tracker: ONB-160` through a connector). Run the register tool's `backlog check`, and correct the proposal until it passes.
5. **Propose them**, one line per change as step 2 says, and ask which the PO wants. Each one then goes through steps 3 to 5, one at a time: nothing is applied before the PO approved its exact text.

Done when each smaller ticket and the edit of the original are proposed, and nothing is applied.
