# PO Kit

An installable kit that turns a coding agent into a Product Owner's assistant: it keeps one reliable register of the PO's projects and derives every deliverable from it. The kit holds no real data; real data lives in a workspace on the machine where the PO works.

## Language

### Where things live

**Kit**:
The installable package of rules, routines, register tool, templates and tests. It never contains real names, real projects or real documents.
_Avoid_: framework, harness, template repo

**Workspace**:
The folder on one machine that holds one PO's real data: the register, the views and that machine's connections.
_Avoid_: project, wiki, repo

**Wiki**:
What the agent knows of the PO's work that lasts: mechanisms, processes, people's roles, terms. A set of linked pages the agent writes and maintains by itself, without asking, from sources it keeps unchanged, and consults to answer the PO at any time. What moves (a status, a date, who owes what) is in the register, never here.
_Avoid_: knowledge base, knowledge centre, memory, documentation

**Check of the wiki**:
The agent's own rereading of the whole wiki, when the PO says "check the wiki", which a daily review offers once a week. It repairs what the raw sources settle, and brings the PO three doubts at most, each with its sources and the answer it recommends. It never settles a contradiction.
_Avoid_: check (which is the register's), audit, health check, lint

**Raw source**:
A note, a document handed over or the full copy of a mail, a chat message, a ticket or a document the collect read, from which the wiki's pages are built. It is kept as it was received and never rewritten, but for what the PO has forgotten and a remark about a person cut from an older wiki; a copied message opens with a short dated note saying who said it and why it is kept. The copy is whole; only that of a very long document, above ten pages or so, may hold a part of it, and says which. Each page names the raw sources it rests on, and when a page and its raw source differ, the raw source is right.
_Avoid_: working note, input, reference

**Older document**:
A document of the PO's document tool last changed more than seven days ago, which no collect reads. The agent offers those of a project once, when the project is created or in a daily, one project a day: ten names at most, found by its keywords. It opens only those the PO picks: what lasts in them goes into the wiki, with their copy, and nothing to the register. The PO may ask for them at any time.
_Avoid_: archive, old file

**Remark about a person**:
What the PO or a message says of somebody's performance or career. It is left out and a note in brackets stands in its place, unless a line of the PO's own rules keeps such remarks: they are then in the wiki and its raw sources only, under a warning in brackets, and shown only when the PO asks about that person. A role, what somebody decides and how they like to work are none.
_Avoid_: personal note, judgement, assessment

**Older note**:
A note filed before the workspace had a wiki, or a file of an **older wiki**, one the PO kept before and names the folder of. It enters the wiki by small batches, on the PO's word, the most recent first; until then it waits, and is no item left halfway. It says how things stood on its day: a later source and the PO's own word win over it, and nothing of it goes to the register.
_Avoid_: archive, history, import, migration

**Forget**:
To take something the PO said or handed over out of the wiki and out of its raw sources, for good, after their yes to exactly what goes. The history, the backups made before and the register keep it: the agent says so, and offers to correct the records. The log says that something was removed, never what.
_Avoid_: delete, erase, archive

**Connections**:
The per-machine description of which sources are reachable and how. (French: fiche de branchements.)
_Avoid_: integrations, config, plugins

**On-request tool**:
A tool the PO connected that the agent reads only when the PO asks, such as the organisation's design boards. No collect and no daily review reads it by itself; what is learned there is recorded with the tool as its source.
_Avoid_: extra source, plugin, integration

**Project folder**:
A folder of the PO's work outside the workspace, tied to one project in the setting `project_folders`. A session the agent starts in it, or in a folder under it, writes to that project only; anywhere else a session covers the whole portfolio.
_Avoid_: workspace, repo, parent folder

**Launcher**:
The workspace's `tools/po.py`, through which every command of the register tool starts, from any folder, as `uv run --no-project --python 3.12 python <workspace>/tools/po.py <command>` in any shell. It lets one operation run at a time on the workspace, refusing a second while one runs; after a save it checks what the register and the day plan now hold, leaves a save receipt, writes the day page again and makes the backup of the day.
_Avoid_: wrapper, runner, entry point

**Install page**:
The page a PO's agent follows to install the kit, to continue an install that stopped, or to remove the kit: `INSTALL.md`, at the root of the repository. It is written for an agent, and holds the only instructions that depend on the agent or on the system. The PO reaches it by pasting one sentence, and types no command.
_Avoid_: setup guide, installation guide, README

**Installation record**:
Where the workspace, the kit's clone and the skills folder are on this machine: the file `po-kit-installation.json` in the skills folder, which the installer writes at the end of each run, with the version installed and the names of what it put there. A practice workspace has a place of its own in it, apart from the PO's. The routines find the workspace through it when nothing nearer gives it. It belongs to the machine, never to the workspace's history.
_Avoid_: config, registry, manifest

**Release**:
A published version of the kit, with a number and a few plain words on what it changes. The daily review offers a new one at its end, once a week at most, and the PO's yes installs it. Work pushed to the kit's repository without one is never offered.
_Avoid_: update (which is installing it), build, latest

**Practice workspace**:
A workspace holding a fictional example, a note and a small wiki, for a new PO who wants to look around before starting for real. It is separate from the PO's own, so nothing fictional enters their register, and nothing is recorded in it once its tour is over. The PO gets it by saying "show me on an example"; the agent offers to delete it at the end of the tour, and does so on the PO's yes, then or any day. The installer makes it, marks it, and removes only a folder that carries that mark; it is never backed up, updated nor restored.
_Avoid_: demo, sandbox, sample data

**Backup**:
A dated copy of the workspace, raw sources included, without the rest of the exported mail, chat messages and tickets, kept in a place the PO chose. There is one per day at most, and a PO may choose to have none. A restore and an update make one too, of the state before them, which the days kept neither count nor delete; it goes beside the workspace when no place can be used.
_Avoid_: snapshot (which is the calendar's), archive, export (which is the register's digest)

**Restore**:
To put the workspace back as one backup holds it, after the PO's yes. The state it replaces is saved first, so a restore can be undone.
_Avoid_: rollback, recover, import

**Problem report**:
A short file on what went wrong with the kit itself, with no personal data or work content. The PO reads it and passes it on; the agent never sends it.
_Avoid_: bug report, crash log, ticket, check report (which is on the register)

### The register

**Register**:
The single set of records stating what is true about the PO's projects. Every view is derived from it.
_Avoid_: backlog, database, wiki, tracker

**Record**:
One entry of the register, of exactly one type: project, commitment, decision, risk or benefit. (French: fiche.)
_Avoid_: card, item, entry, note, ticket

**Project**:
A stream of work the PO follows: a product the PO steers, a contribution to someone else's product, or a service rendered to the organisation. The register stores it under its first name, `subject`: the folder `register/subjects` and the names of the fields keep that word, which no PO reads. The ticket tool's own project is always a tracker project.
_Avoid_: subject (the stored name), workstream, initiative, epic

**Client**:
An organisation, team or market the PO's projects serve, listed by name in the settings when the PO wants to tell them apart. A project names the clients it concerns; one that names none concerns them all. A PO who lists none never sees the word.
_Avoid_: client bank, customer, account, stakeholder

**Commitment**:
Something one named person owes another, with or without a due date. Actions are commitments.
_Avoid_: task, action item, todo

**Effort**:
The days of work a commitment of the PO takes: estimated when it is recorded, real once it is done. Only the PO's own commitments carry one.
_Avoid_: workload (except the workload view), time spent, charge

**Kind of task**:
One of the short list of kinds in the settings that a commitment of the PO names, such as steering pack. The register tool learns, per kind, the ratio of real to estimated effort, and adjusts each estimate by it.
_Avoid_: category, task type, label

**Latest start**:
The day a commitment of the PO must be begun to be done in time: its due date minus its adjusted effort in working days, minus a margin. It enters "Start soon" on the day page once it falls within the lead; both are settings, in working days.
_Avoid_: deadline, start date, kick-off

**Usable share**:
The share of the free time the meetings leave that the PO really spends on their tasks: 70% to start with, then learned by the register tool from the real efforts of the PO's done tasks.
_Avoid_: capacity, availability, focus factor

**Decision**:
A choice that has been taken, or that is awaited from a named person. When several people discussed it, its record names the page of the wiki that tells who argued for what and why.
_Avoid_: resolution, agreement

**Risk**:
A threat to a commitment, a blocking decision that cannot wait, or a significant stakeholder misalignment.
_Avoid_: issue, blocker (except in the heading "Blockers and decisions expected from the sponsor" of the weekly synthesis), alert

**Benefit**:
A gain a project promises: a metric with its unit, its baseline, its target and the one person who measures it, and the values measured over time, each stated by a person with its source and the date it was measured. A project may hold several. (French: bénéfice.)
_Avoid_: KPI, outcome, value (except a measured value of a benefit)

**Objective**:
One of the PO's numbered goals for a review period. Records can be attached to objectives.
_Avoid_: goal, KPI, target

**Sponsor**:
The person the PO reports to, and the recipient of the weekly synthesis.
_Avoid_: manager, stakeholder; boss, but on the help card, as the PO's own word

### What a record says about itself

**Horizon**:
Where a project sits in time: now, next or later.
_Avoid_: phase, priority, status

**Work changes**:
Whether a project changes the way people work, or only adds a tool: yes, no or unknown, with one sentence. The agent asks it for every new project.
_Avoid_: transformation, impact, change management

**Score**:
The agent's rating of a project from 1 to 5, with one reason: its value, its feasibility or its risk. Proposed as an interpreted operation, it counts once the PO says yes.
_Avoid_: rating, grade, priority

**Mark**:
The answer, yes or no with its reason, to the one question the PO names in the settings for every project, such as "AI Act high-risk" or "Uses patient data". Shown beside the score, never in it; never legal advice. A PO who names none has no mark.
_Avoid_: check (the register tool's verification), flag, compliance status, AI Act mark

**Clearance**:
Whether someone with authority has approved work on a project: cleared, pending, missing gate, or none, which is what a project carries until a clearance is stated. It is independent of the horizon. (French: pastille « feu vert ».)
_Avoid_: approval status, validation, sign-off

**Missing gate**:
The clearance of a project whose work exists while a mandatory gate is missing. (French: validation manquante.)
_Avoid_: out of frame, non-compliant, blocked, unapproved

**Gate**:
A mandatory approval step defined by the organisation's governance, such as an architecture review before development.
_Avoid_: checkpoint, control, milestone

**Evidence level**:
How the content of a record is known: fact, reported or hypothesis.
_Avoid_: confidence, certainty

**Source**:
Where the content of a record came from, when it was read and, for a mail, a chat message or a ticket kept whole, the name of its copy among the raw sources.
_Avoid_: origin, reference

**Supersede**:
To replace a record by a newer one while keeping both, linked to each other.
_Avoid_: delete, overwrite, archive

**Stale**:
Said of a record or a source that has not been updated within its allowed delay. A commitment, decision, risk or benefit recorded or updated for a project counts as an update of that project. An open benefit is stale when no value was measured within the delay of a project.
_Avoid_: outdated, old (except "older than" its delay for an inbox note or an unclassified item), expired

### How the register changes

**Routine**:
A named procedure the agent follows on request, installed as a skill whose name says the one thing it does, such as po-kit-prepare-weekly. A text that several routines follow, such as the collect, lies beside them and is no skill.
_Avoid_: workflow, command, agent

**Register tool**:
The only program allowed to write the register. It runs without any model.
_Avoid_: script, CLI, engine

**Collect**:
The part of the daily review that reads the notes handed over and the connected sources, and produces a proposal. No other routine reads news.
_Avoid_: sync, import, capture (which records what the PO states), refresh

**Daily review**:
The PO's own conversation with the agent, started each working day by saying "daily": the centre of the kit. The agent prepares within a time budget from what changed since the last review and reads the approved scopes; it collects what arrived since the last collect and reads the calendar; then it picks what deserves attention and says why, asks one question at a time, each with its recommended answer, and keeps the exact question that waits for the PO; it records what is agreed as the conversation goes, agrees the day plan with the PO, raises the next weekly ahead of time, and ends, complete or partial, by writing the day page. The daily, for short. It holds what the briefing offered after the morning page did; the setting `briefing_minutes` and the open questions' `last_briefing` keep that older word.
_Avoid_: stand-up (the team's daily meeting, which the kit only briefs like any other meeting), briefing, morning meeting

**Tour**:
A new PO's first daily review, held right after the installation on their own notes or their answers about what they work on, or on the example of a practice workspace.
_Avoid_: onboarding, tutorial, demo

**Help card**:
The one-screen list of what the PO can say to the agent, with the exact name of the skill that answers, shown at the end of the tour and whenever the PO asks for help.
_Avoid_: manual, documentation, menu

**Capture**:
How what the PO states or pastes during a conversation is recorded, meeting notes, an explanation or a correction, whether they came to update a project or to add to the wiki: the PO never sorts, and one text may feed both; the plain facts are saved at once, the rest waits for the PO, and the PO's original words are kept. A correction replaces what was recorded, which its history keeps. "Do not save" saves nothing of the message, nor of what follows on its topic.
_Avoid_: collect (which reads the sources), note-taking, logging

**Question on a project**:
What the PO asks of a project or of all of them: progress, decisions and why, promises, risks, history, technical details. The agent answers from the register, the pending proposal, the notes and the wiki, with their citations, and says what none of them holds. A question changes nothing; a comparison or an analysis the PO asks for becomes a page of the wiki.
_Avoid_: context, summary, recap, memory

**Inbox**:
The folder where the agent keeps a note the PO handed over until it is recorded and filed with the raw sources. It is never named to the PO; a file they put there is read by the next daily.
_Avoid_: drop zone, staging

**Watch list**:
The people, keywords, tracker projects, queues, single tickets and chat channels attached to a project. It bounds what a collect may read. A keyword searches the mail, the chat and the documents; a person searches no document. A chat channel is a channel or a group chat. A one-to-one chat is read whole with a person of a watch list; in any other, only the messages that hold a keyword of a watch list are read, and the rest is never read. No routine lists a source's folder as a whole: it opens only what the watch lists match, by its path.
_Avoid_: filter, scope, query

**Unclassified**:
Collected material that looks relevant but matches no project, held for the PO to say which one it belongs to. What it explains goes into the wiki, which needs no project.
_Avoid_: misc, backlog, pending

**Cutoff**:
How far a collect has read a source: the next collect reads that source since its last cutoff.
_Avoid_: checkpoint, cursor, watermark

**Scope**:
One entry of a watch list in one source that is on, as the mail of the tech lead, with a cutoff of its own. A new entry starts seven days back; a source with scopes is read scope by scope, and a scope counts as read only once the collect that read it is applied.
_Avoid_: catch-up, backfill, watch gap

**Capability proof**:
The source set-up's readiness proof: the dated evidence that a connection makes one search, as the mail of a person, within bounds. A scope whose search has no proof, or a proof that it is unsupported, is not read, and its source is not covered. A folder of exported files needs none.
_Avoid_: verification, health check

**Suggestion**:
A way to follow a project that the evidence reveals (a person, a keyword, a ticket, a queue, a channel), kept by the source set-up as a question for the PO. It never enters the register without the PO's yes; one refused is not offered again.
_Avoid_: auto-watch, discovery

**Set-up question**:
A question of the source set-up about a project under Now or Next: nothing to follow, no ticket while the tracker is read, no document folder. It is asked in the daily review; one deferred comes back seven days later.
_Avoid_: watch gap, ask_on

**Installation question**:
One of the three questions the PO may skip at the installation: the working hours, the backup, the connected tools. The workspace remembers each as answered, skipped or declined. One skipped is asked once more, at the first daily review after the tour, then never again; the PO may answer it at any time. The workspace also keeps the names of the connected tools the PO has heard of, so that a new one is offered once, and that the PO was told what a backup holds.
_Avoid_: set-up question (which is the source set-up's), open question, optional setting

**Cap**:
The most items a collect reads per source, set in the settings.
_Avoid_: limit, quota, batch size

**Collect state**:
What the workspace remembers of the collects: for each source, how far it was read and how many items were read, and which sources were not covered.
_Avoid_: sync state, cursor file, collect log

**Calendar snapshot**:
What the daily review or the day page read of the PO's calendar, the working day before today, today and the next ten working days: each meeting with its start, end, title, attendees, status and, when the calendar gives one, its identifier, and the all-day absences. What the agent booked is in it, and is no meeting.
_Avoid_: agenda, schedule, calendar sync

**Day plan**:
The PO's plan for one day, a table of times and activities: the meetings, the work blocks, the lunch break and the margins. The agent proposes it in the daily review and saves it only once the PO accepts it; once agreed it keeps its blocks and their identifiers when the calendar or the register changes, until the PO agrees a new one, and the progress made on each block is recorded beside it. A meeting the PO does not attend stays in it, skipped. A meeting the calendar adds or drops after the agreement is shown on the day page, and the agent offers a re-plan. Only the register tool's `dayplan` writes it.
_Avoid_: schedule, agenda, timetable

**Margin**:
The time kept free of planned work at the start and at the end of the PO's day: the first and the last hour of their working hours in a new workspace, shorter or none on their word. A real meeting that falls in one stays; the free time and the workload leave it out. The day page calls it reserved time.
_Avoid_: buffer (a pause inside the plan), the margin of "Latest start", which is in days

**Session**:
One work block of the day plan, held by the PO with the agent on one project. It opens when the PO says "let's start" and confirms which one, and it is over once what was done is noted on the plan and in the register, or the PO says that nothing was. Nothing starts it by itself.
_Avoid_: meeting (which has other people), task, slot; the session of a project folder is another thing, a conversation opened with the agent there

**Booking**:
A work block of the agreed day plan, or a session agreed for a later day, that the agent wrote in the PO's calendar, for the PO alone, once the PO allowed it; or one of the two events that block the margins there, each week from Monday to Friday, once the PO said yes to that too. The workspace keeps the list of them: an event that is not in it is the PO's, and the agent never touches it. A new plan moves, renames or deletes a booking; when the PO moves it in the calendar, the plan follows, and once they delete it, it is not booked again. The two of the margins move only when the PO's hours change and they say yes.
_Avoid_: appointment, reservation, invitation

**Invitation**:
A meeting with other people that the agent creates in the PO's calendar, which sends it at once. The PO reads it whole first, each address with where it was found, and gives back its approval code; any change takes a new one. Once sent, it is a meeting like the others: the agent never moves, cancels or answers it.
_Avoid_: booking (which is for the PO alone), request, event

**Occurrence**:
One meeting at one start, as the calendar gives it, with its identifier when it has one. A brief and the agent's notes are tied to an occurrence, never to a title alone, and a meeting concerns only the projects the PO confirmed for it.
_Avoid_: event, instance, slot

**Backlog alert**:
A ticket of a watched project the agent flags, kept in the workspace state and counted on the day page: open for work a recorded decision dropped (citing that decision), describing the same need as another ticket, not ready for a refinement session near (no acceptance criteria, no estimate, a dependency not cleared), or stale. It is about the ticket, never about who works on it; the PO decides what to do, and the agent never closes or merges a ticket.
_Avoid_: backlog issue, ticket warning, hygiene report

**Refinement session**:
A meeting of the calendar snapshot whose title holds one of the words of the setting `refinement_words`. From five working days before it, the agent lists the tickets not ready for it.
_Avoid_: grooming (except as a word of the setting), backlog review

**Proposal**:
The list of register changes a routine has prepared and that awaits validation. Nothing reaches the register except through an applied proposal.
_Avoid_: draft, patch, changeset

**Change proposal**:
The changes to the tracker the agent prepares, kept in the workspace state apart from the proposal: each creates a ticket or edits one of its texts (title, description, acceptance criteria), with the exact text before and after, its reason and its source. Each is applied only after the PO said yes, reviewed the exact change and approved it, one at a time; a change that would delete, close, reopen or move a ticket, or touch another field, is refused.
_Avoid_: ticket update, tracker sync, changeset

**Ticket draft**:
A change of the change proposal that creates a ticket, written from the ticket template from a note that describes work for the team: a title, a user story with a definition of ready, and acceptance criteria as a checklist. A need a ticket already covers is not drafted; a need the note leaves unclear is an open question. The template of the organisation, in the workspace, replaces the kit's there only.
_Avoid_: story, generated ticket, backlog item

**Applied-change log**:
The register tool's list, in the workspace state, of every change to the tracker applied: the date, the change, the ticket, the field, the text before and after, who approved it and how it was applied. It is committed with the next apply.
_Avoid_: audit trail, history (which is a record's), journal

**Open question**:
A question a routine could not settle, kept in the workspace state with the record or project it concerns, the agent's recommended answer and the day it was added, until the PO answers it. The agent asks it when its moment comes: when the PO talks about its project, or in the daily review.
_Avoid_: todo, pending question, query

**Plain fact**:
An operation of a proposal that is quoted from a source, as opposed to an interpreted one: a decision, a status change, a deadline inferred.
_Avoid_: raw fact, literal, quote

**Validation mode**:
The setting, all or interpreted, that says whether a routine waits for the PO before applying anything, or applies plain facts at once and waits only for interpreted operations.
_Avoid_: approval mode, auto-apply, trust level

**Check**:
The verification of the whole register and of its staleness, run by the register tool.
_Avoid_: lint, audit, validation

### What comes out

**View**:
A document generated from the register for reading. It is never edited and always carries a stamp.
_Avoid_: report (except the check report), page (except the day page), dashboard

**Stamp**:
The header of a view stating when it was generated, which register state it reflects and which sources were not covered.
_Avoid_: header, metadata, footer

**Portfolio view**:
The view listing every active project by horizon, with its clearance and its clients. Asked for one client, it keeps to that client's projects and those that name no client, and names no other client: "another client" stands in place of a name. The governance checklist does the same.
_Avoid_: roadmap, board, portfolio overview

**Ranked portfolio**:
The view ranking the active projects by value times feasibility, highest first, with risk, the mark and whether the work changes beside the score; the projects without both scores follow, not scored. Asked for one client, it keeps to the projects the portfolio view keeps, and names no other client.
_Avoid_: priority list, leaderboard, scoring board

**Proposed order**:
The view of the order the agent proposes for the top of the backlog, the ticket to take first at the top, each with why it stands there, citing a project's horizon, a commitment's due date or a decision. Nothing is moved in the tracker: reordering is the PO's.
_Avoid_: backlog ranking, prioritisation, ranked portfolio (which ranks projects)

**Split**:
The agent's proposal to cut a ticket too large for one sprint into two to four smaller tickets: a `create` change for each, and an `edit` of the original's text saying what remains, each in the change proposal and approved one at a time. The original is never closed.
_Avoid_: breakdown, decomposition, sub-tasks

**Intake card**:
The view of a project taken in from a request a colleague sends the PO, written from a template: the problem, who asks, the expected gain, whether the work changes, the mark when the PO names one, and the clearance, with its clients when the PO lists clients. A part not given is shown as such. A request taken in is a project under Later, pending; a refused one is closed with its reason. (French: fiche de demande.)
_Avoid_: intake form, request form, use case sheet

**Check report**:
The view the check writes, errors first, then warnings grouped by rule: the one view named a report.
_Avoid_: check results, audit report, lint output

**Day page**:
The view the register tool writes for the PO to read in a browser, each morning, at the end of each daily review and again after each save: the day plan the PO agreed, or until then the calendar's meetings, the lunch break, the margins and the free time; beside the day, Do first, Start soon with the workload, what the PO owes and is owed, decisions, messages awaiting a reply, backlog alerts and To sort; every pending line in a second view. Its header says what the last daily review covered and how far each source was read. The one view named a page. It was the morning page, a name its command `morning` and its file `views/morning.html` keep.
_Avoid_: dashboard, daily report, morning view, morning page

**Weekly synthesis**:
The view written each week for the sponsor.
_Avoid_: weekly report, weekly brief, status report

**Weekly presentation**:
The view written for the PO's weekly with the sponsor, to be shown on a screen: a dashboard of the projects, one project at a time, the decisions to take and what blocks, the plan, one annex. Written at the same request as the weekly synthesis, from the same export and the same state of the register, and verified like it; a correction is made in the register, then both are written again.
_Avoid_: deck, slides, steering pack (which is for a committee)

**Private notes**:
The page written with the weekly presentation for the PO alone: what to ask, whom to ask, the steps agreed last week and whether each is done. The presentation never leads to it.
_Avoid_: speaker notes, annex

**Stage**:
A step of a project's life that the organisation names in the settings, such as scoping, design, tests, with a weight each if it wishes; a project records the stages it passed and the one it is in. It is not a gate: a gate is a mandatory approval; a stage measures progress.
_Avoid_: phase, milestone, gate

**Word of the week**:
The one word the register tool gives a project in the weekly presentation for what happened to it in the period: new, stage passed, postponed, in progress, or no change, the first that applies.
_Avoid_: status, trend, label

**Steering pack**:
The view the register tool writes for a steering committee of the calendar snapshot, from the register and the agent's commentary: one HTML deck of six slides in a fixed order, one landscape page each, a long list going on over the slides after its own, verified like the weekly synthesis. It covers one project, several or all, and the choice is kept for the next committee of the same title. The day page offers it from five working days before the committee until it exists. The PO presents it and shares it as a PDF; it counts for nothing until the PO uses it. (French: dossier du comité.)
_Avoid_: board pack, slides, presentation (which is the weekly's)

**Meeting brief**:
For one occurrence of a meeting of the calendar snapshot: the projects the PO confirmed it concerns, or every project under Now and Next for the PO's weekly, their open commitments, the decisions awaited and what each still lacks. A meeting whose projects are not confirmed lists the projects whose watch lists its title and attendees match as candidates, and brings none of their work.
_Avoid_: meeting prep, briefing (which the daily review replaced), agenda

**Do first**:
The three actions the agent recommends the PO start the day with, at the top of the day page, each with one line of why. A commitment of the PO whose latest start is today or past and that is not started is always among them.
_Avoid_: top priorities, focus list, today's tasks

**Backlog alert**:
A ticket of a watched project that the day page points out: one that contradicts a recorded decision, one not ready for the next refinement, or one that is stale.
_Avoid_: ticket warning, backlog issue

**Reminder**:
A draft the agent offers to chase a commitment owed to the PO that is late. The PO sends it; the agent never does.
_Avoid_: chaser, follow-up

**Nudge**:
A draft the agent offers for a commitment owed to the PO that is due within three working days with no sign of progress, before it slips. The PO sends it; the agent never does.
_Avoid_: ping, reminder (which is for one already late)

**Export**:
The digest of the register for a period that the register tool prints: the material the weekly synthesis is written from.
_Avoid_: dump, extract, report

**Verify**:
To check a stored view against the register: its stamp is present, and every record identifier it cites exists and is current.
_Avoid_: validate, review, proofread
