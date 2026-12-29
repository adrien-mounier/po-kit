---
name: po-kit-review-backlog
description: Review the backlog of the PO - tickets not ready for a refinement session near, duplicates, stale tickets, tickets still open for work a decision dropped - or suggest an order for its top. It changes no ticket. Use when the PO says "check the backlog" or "order the backlog", asks what the team should take next or to prepare a refinement, or in French "vérifie le backlog" or "ordonne le backlog".
---

Before this routine, read [workspace resolution](../po-kit-workspace-resolution.md), resolve the declared PO workspace and read its local context. All paths below are relative to that workspace.

# Review the backlog

You read the tickets and say what needs the PO's eye; what to do with one stays theirs. **You never delete, close, reopen or move a ticket, and never change a field.** A text to reword or a ticket to split is for [write tickets](../po-kit-write-tickets/SKILL.md).

Work under the workspace's rules: read `AGENTS.md` there first when it is not already in your context. The tracker is read as [the sources of the collect](../po-kit-collect-sources.md) say, never listed.

## Backlog health

When the daily sends you here, or the PO asks you to check the backlog (a refinement to prepare, duplicates, stale tickets, tickets against a decision). **You flag; the PO decides.** You never close, merge, move or re-estimate a ticket, and you propose none of that: what to do with a ticket flagged stays the PO's, in the tracker. Your write here is `state/backlog-alerts.json`, your backlog alerts, in the format `AGENTS.md` gives in its section "Backlog alerts".

1. **Know what to prepare.** Run the register tool's `backlog alerts`. It checks the alerts kept, and names each refinement session of the calendar snapshot within five working days: `Refinement session to prepare: <title> on <date>`.
2. **Read the tickets.** For each tracker project, each queue and each ticket of the watch lists of the active projects, search the tracker as `po-kit-collect-sources.md` says in its step 2, the tracker project's key or the ticket's as the word, whatever the tickets' dates, and open what the search returns, nothing else. A ticket whose status says done, closed or cancelled is not open: leave it out. A ticket another one waits for is found by searching its key.
3. **Flag**, writing `state/backlog-alerts.json` whole, each list present even when it holds nothing (`[]`), each alert with the ticket's key in `ticket` and its title in `title`:
   - `contradictions`: an open ticket for work a decision of the register dropped or ruled out. Read the decisions in the register: `decision` is the identifier of one taken and not superseded, and `why` says in a few words what it dropped.
   - `duplicates`: two open tickets that describe the same need, in the same words or not. One alert per pair: the ticket with the higher number in `ticket`, the other in `same_as`, and in `why` the need they share.
   - `not_ready`: only when step 1 named a refinement session; `[]` otherwise. Each open ticket that lacks one of these: acceptance criteria (its text gives none), an estimate (it gives none), or a dependency cleared (it waits for a ticket that is not done). `missing` lists what it lacks, from `acceptance criteria`, `estimate` and `dependency`; `waits_for` names the ticket it waits for.
   - `stale`: each open ticket whose last update, as the ticket gives it, is older than `delays_in_days.ticket` of `settings.json`, 60 days when it gives none. `updated` is that date, as `2025-12-15`.

   **An alert is about the ticket, never about a person.** No alert names who works on a ticket, reported it or let it wait, in any word.
4. Run `backlog alerts` again. When it refuses the file, correct it as it says and run it again.
5. **Acceptance criteria, when the PO asks.** For a ticket not ready for lack of acceptance criteria, you may propose criteria as a change to the tracker, as "2. Propose a change the PO asks for" in [write tickets](../po-kit-write-tickets/SKILL.md) says: an `edit` of its field `acceptance criteria`, the text before as the ticket holds it (`""` when it has none), the criteria after drawn from the ticket and the register. You never set or propose an estimate: it is the team's.
6. **Tell the PO**, one line per alert: the ticket, what is wrong, and the decision it goes against, by its identifier; then, for a refinement session near, its tickets not ready with what each lacks. Say that what to merge, close or keep is theirs to decide.

When the daily sent you, stop after step 4: the day page shows the alerts.

Done when `backlog alerts` accepts the file, and every ticket flagged is in it under each thing wrong with it.

## Propose an order for the top of the backlog

When the PO asks how to order the backlog, or what the team should take next. Reordering is a move, which stays the PO's: you give the order, the PO reorders in the tracker.

1. **Read the register**: run the register tool's `export` with the date four weeks before today. It prints the active projects with their horizon, the open commitments with their due date, the pending decisions and the decisions taken since, each with its identifier.
2. **Read the backlog**: search the tracker once for each tracker project, each queue and each ticket of an active project's watch list, as `po-kit-collect-sources.md` says, and open what the searches return. The tickets not done are the backlog.
3. **Place at most `backlog_top` tickets** (`settings.json`, 10 when it is not set), the ticket to take first at the top: one that serves a project under Now before Next before Later; among them, one that a commitment due soon or a decision awaited by a date waits on before one nothing waits on. A ticket for work a decision taken dropped is not placed: tell the PO. A ticket no record places is left out of the order.
4. **Write `state/backlog-order.json`** as the workspace rules show: each ticket's key, its title and `why`, one sentence that cites by its identifier in square brackets the record that places it, as the export prints it: the project `[mobile-onboarding]`, the commitment or the decision. A record the export does not print, or that is superseded, is never cited. When the ticket does not itself name that record or its project, and you inferred the link from its words, add `"inferred": true`: the view marks that reason inferred, for the PO to check.
5. Run the register tool's `backlog order`. It writes the view `views/backlog-order.md`. When it refuses the order, correct what it lists and run it again.

Then tell the PO: the order, one line per ticket with its reason; the view to open; the tickets left out and why; and that nothing was moved in the tracker: reordering the backlog is theirs, there. You never move a ticket, nor change its rank, priority or sprint, whoever asks.

Done when the view is written and the PO has the order, or knows why there is none.
