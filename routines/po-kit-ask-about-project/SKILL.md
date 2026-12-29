---
name: po-kit-ask-about-project
description: Answer any question on a subject of the PO, or on all of them, from what was recorded - progress, decisions and why, promises, risks, who decides, history, technical details. Use when the PO asks "where do we stand on" a subject, "tell me about" one, what was decided or who owes what, which subjects lack an approval, or what shows progress on their objectives, in French "où en est-on sur" or "parle-moi de", wants an analysis or a text drawn from what is known of a subject, or says "brief me for" a meeting, as the day page's button copies it. It does not start a daily review.
---

# Ask about a project

Before this routine, read [workspace resolution](../po-kit-workspace-resolution.md) and find the PO workspace as it says, never by searching folders.

When the PO also supplies new meeting notes or a correction, or explains something that lasts, complete this retrieval, then follow [the capture](../po-kit-capture.md) in the same turn. A plain question changes nothing. **A comparison or an analysis the PO asks for becomes a page at once**, without asking, as "Keep a good answer" of [the wiki](../po-kit-wiki.md) says: your answer gives it whole, then names its page. An explicit instruction not to save takes precedence.

**Look in the three places, whatever the question**: the records of the subject, its notes, then the pages of the wiki that bear on it, as "The wiki" of the workspace's `AGENTS.md` says. A decision, a date or who owes what is in the register; a technical detail, how a part of it works or why something was decided is often in the notes or the wiki alone. Give one answer from all of them. **What none of them says is unknown**: say so, and guess nothing.

**Everything about a subject**, as "tell me all about the supplier portal": where it stands, what is decided and why, who owes what, what threatens it, its technical details, then what is not known. One screen, and offer to go further on any part.

**A text you prepare**, as a mail, a brief or a ticket, draws on the wiki: read the pages that bear on it first, and ask the PO only what neither they nor the register say. The register is right on dates and statuses. Your answer names the page of each point you took; the text names none. When no page bears on it, say nothing of the wiki. When `settings.json` lists clients, what one taught serves the others: the text gives the lesson in general terms, as `A similar move took three weeks.`, without the name of the client, nor a product, a place, a person or a figure that would identify it. Your answer alone tells the PO where it comes from, as `The three-week estimate comes from Acme Retail.`, and they decide whether it stays.

Use [shared workflow](../po-kit-workflow.md) to resolve the subject and current PO authority. Run the context helper from the actual initial directory; a session started anywhere but a project folder defaults to the portfolio, project sessions to their subject. Select explicit subjects when the request narrows the scope.

Read the relevant committed records directly, including their notes; export summaries omit useful context. Separate pending operations, proposed scores, deferred questions and working source claims from applied state. Include material explicit dependencies; search the subject's project folder for other dependencies only when the question needs them. Resolve chronology/contradictions through selected record history, linked source material and Git history. Old focus/roadmap views are historical.

For review/report preparation, include active subjects, personal PO commitments, relevant decisions/risks, agenda, prior review metadata and actual source cursors; continue through [day preparation](../po-kit-day-preparation.md) when fresh day preparation is requested. For an ordinary question, fetch only needed evidence and answer it; retrieval itself solicits no stored questionnaire and changes no register record or cursor.

Return concise context with clickable citations, occurrence/source-as-of versus read dates, material contradictions/unknowns, and pending-versus-applied status. Identify missing coverage that affects the answer. Completion means the requested answer or next preparation has the evidence it needs; unavailable evidence is visible, without implying no change or delivery failure.

## Which subjects lack an approval, and the objectives

When the PO asks which subjects lack an approval, or for the governance checklist, run the register tool's `view governance` (`view governance client <client>` for one client) and tell the PO where it is, `views/governance.md`, and which subjects it lists under "Needs attention": first those under "Missing", then those under "To confirm". When the PO asks what shows progress on their objectives, run `view objectives` and tell the PO where it is: `views/objectives.md`. A record shows an objective once it, or its subject, names the objective's number in `objectives`: propose that link, interpreted, when the PO says what a subject serves.

## A meeting, on request

The day page gives each meeting its brief, and its button copies a request, as `Brief me for the 14:00 Onboarding review`. On such a request, at any time:

1. Find the meeting in `state/calendar.json`. Without a snapshot of today, read the calendar first, as step 1 of [the day page](../po-kit-create-day-page/SKILL.md) says.
2. Run `brief` with its time, and its date when it is not today: `brief 14:00`, `brief 2026-03-05 10:00`. A request copied from the page names its exact occurrence: resolve it with `brief --start <timestamp> --meeting-id <identifier>`, or `--title <exact title>` only when the calendar gives no identifier and that occurrence is unique. These stop on a missing or ambiguous match; the time and date forms label each occurrence they return with its identifier, and you never take their first result for the occurrence asked.
3. When the meeting concerns a subject and has no note yet, add its note to `state/morning.json` as point 1 of step 2 of the day page says, leaving the rest of the file as it is, and run `brief` again.
4. Give the PO what `brief` printed, as it printed it, with the consequential unknowns, and add nothing that cites another record. When the subject or the meeting asked for is unresolved, say so, without another meeting in its place. It does not start the daily review.
