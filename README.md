# PO Kit

A kit that turns a coding agent into the assistant of any Product Owner or Product Manager, the PO below, whatever their organisation. The agent reads the PO's notes, mail, tracker, chat, documents and calendar, keeps one register of the PO's projects, holds the PO's daily review, and writes the PO's day page, weekly synthesis and presentation, and steering pack. It recommends; the PO decides. It sends nothing and changes nothing in a source without the PO.

**To start, paste this sentence into your agent**, Claude Code or Codex, on Windows or on a Mac. You type no command ([what to expect](#install)):

> Install the PO Kit from https://github.com/adrien-mounier/po-kit and follow its install page. Ask me before you install anything on my computer.

**How far it is proven.** This is the first version. Its tests pass on Windows and on a Mac, but nobody outside the project has installed it on a Mac yet. This version was tried with Claude Code; it is made for Codex too, but has not been tried with it yet. Mail, calendar and documents were tried on fictional tools that answer as Google's do, and once on a real Google account; this version has been tried on no other service. When something goes wrong, say "report a problem" to your agent: it writes a report with the names it knows taken out, for you to read before you send it.

The kit is free to use, change and share, at work too, under the [MIT licence](LICENSE).

Every example in this repository is fictional. Words are defined in `GLOSSARY.md`.

## How it fits together

- **The kit** is this repository: the routines, the register tool, the workspace template and their tests. An update replaces it whole.
- **The workspace** is a folder on the PO's machine, under version control. It holds the PO's data and is never touched by an update, but by the migration once, when an earlier kit made it (below), and to add the folders of the wiki, empty, when it lacks them:
  - `register/`: the projects, commitments, decisions, risks and benefits, one file each;
  - `inbox/`: where the agent keeps a note the PO handed over until it is recorded, then filed in `raw/`; the PO never has to open it;
  - `raw/`: the raw sources of the wiki, kept as they were received;
  - `wiki/`: what the agent knows of the PO's work that lasts, in linked pages it writes and keeps current, with their list, `index.md`, and its log, `log.md`. The launcher's `wiki save` saves both folders, refuses a raw source that was changed, and says which links, pages and sources do not hold together;
  - `views/`: what the agent writes for the PO to read: the portfolio, the day page, the weekly synthesis, presentation and private notes, the steering packs, the check report;
  - `state/`: the agent's work in progress: the pending proposal, its open questions, the calendar snapshot, the day plan, the lists of what it booked and of the invitations it sent, the daily review's preparation, the source set-up, the backlog changes and alerts;
  - `settings.json` and `connections.json`: the PO's, edited by hand (below);
  - `workspace-context.md`, when the PO writes one: their role, who decides what, and the local rules of their organisation. The agent reads it before any task; where it and a routine differ it wins, but never over the workspace rules. The kit never writes it, but for the migration, which may add to its end once (below).
- **The register tool**, `tools/register.py` in the workspace, is the only writer of the register and the views. It also chooses what a collect opens in a source: the matches of its searches, oldest first, up to the cap, none read twice and none left out (`select`). The agent never edits a record itself: it leaves a proposal, and the tool checks it, refuses it whole if anything is wrong, and writes it once the PO agreed. A record is updated, superseded or closed, never deleted.
- **The launcher**, `tools/po.py`, starts every command of the register tool, from any folder, as `uv run --no-project --python 3.12 python <workspace>/tools/po.py <command>`: the same line in any shell, on Windows and on a Mac. It lets one operation run at a time on the workspace, and after a save it checks what was saved, then writes the day page again.
- **The other tools** under `tools/`: the day page and its day plan, the weekly presentation, the source set-up and the daily's helper. The register tool and the launcher start them with the Python they run on.
- **Python only.** The whole kit is Python, standard library only, started through `uv` with Python 3.12, the version it is tested on; the one-slide visual of the weekly is the single exception, and it says which packages it lacks.
- **The routines**, under `routines/`, are the skills the agent follows. The installer copies them to the folder where the agent looks for its skills.
- **The workspace rules**, `AGENTS.md` (and `CLAUDE.md`, the same for another agent), sit in the workspace and bind the agent whatever the routine.

## When to use what

The PO says what they want in their own words, and the agent picks the skill; they can also call a skill by its name. "help" lists every skill with its exact name in the conversation, and a number gives the detail of one line.

| The situation | What to say | The skill |
|---|---|---|
| My day begins | "daily" | `po-kit-start-daily` |
| I want my day at a glance | "day page" | `po-kit-create-day-page` |
| I have an hour to work on what I planned | "let's start", or the name of the work | `po-kit-start-planned-work` |
| Someone asks me for something new | "new project" | `po-kit-add-project` |
| I come out of a meeting, or a decision was taken | tell the agent, or paste the notes | `po-kit-update-project` |
| Someone asks me for news of a project | "where do we stand on…" | `po-kit-ask-about-project` |
| I have more projects than time | "rank my projects" | `po-kit-rank-projects` |
| My boss wants an update | "weekly" | `po-kit-prepare-weekly` |
| A steering committee is coming | "steering committee" | `po-kit-prepare-steering-committee` |
| A ticket is unclear or too large | "reword ticket…" | `po-kit-write-tickets` |
| A refinement is near, or I no longer trust my backlog | "check the backlog" | `po-kit-review-backlog` |
| I learnt how something works, or who decides what | explain it to the agent | `po-kit-add-to-wiki` |
| I forgot how something works, or who decides it | "how does… work?" | `po-kit-ask-wiki` |
| I doubt that the wiki still holds | "check the wiki" | `po-kit-check-wiki` |
| I said something that must not stay | "forget that" | `po-kit-forget-information` |
| I do not know what to say, or something fails | "help", "report a problem" | `po-kit-help` |
| I want to connect a tool or change my hours | "connect my calendar" | `po-kit-change-settings` |
| I want the new version, or a copy of my work | "update", "backup", "restore" | `po-kit-update-and-backup` |

Every skill of the kit starts with `po-kit`, so that the PO can tell them from the others: in Claude Code, typing `/po-kit` lists them. The full guide is in [English](routines/po-kit-guide-en.md) and in [French](routines/po-kit-guide-fr.md).

## What the PO says

| The PO says | The agent | Routine |
|---|---|---|
| "daily" | reads what arrived since the last daily (mail, tickets, chat and documents within the watch lists, and the notes handed over) and the calendar, and records the plain facts; then holds the daily review, the PO's own conversation with the agent (not the team's stand-up, which it briefs like any meeting): picks what deserves attention and says why, asks one question that matters at a time and keeps the exact question that waits, records what is settled as the review goes, presents the day plan as a table of times and activities and saves it once the PO accepts it, books its work blocks in the PO's calendar when they allowed it, raises the next weekly ahead of time, and ends by writing the day page | `po-kit-start-daily` |
| "day page" | looks at the calendar, then writes the day page from what is recorded: the day plan the PO agreed, or until then today's meetings with a brief each, the lunch break, the margins and the free time; what to do first, messages awaiting a reply, what to start soon, the workload of the next ten working days, backlog alerts, reminders, and every pending line in a second view. It reads no news and says when they were last read; then it offers the daily. "morning" works too | `po-kit-create-day-page` |
| "let's start", "let's work on what I planned at 10" | starts the work the PO names at once; on "let's start" alone, asks which, naming the block the day plan holds for this hour, or the nearest one with the others of the day. It sums up the project, says what the block must produce and begins the work; at the end, notes what was done on the plan and in the register. With no plan today, asks what to work on. It needs no calendar | `po-kit-start-planned-work` |
| "new project" | asks a few questions, then proposes the project; says what to follow for it and brainstorms its benefits. "new subject" works too | `po-kit-add-project` |
| states what was agreed, or pastes meeting notes or a correction, in any conversation; "close it"; a benefit measured | records the plain facts at once and leaves the rest waiting for the PO, keeping the PO's original words; a correction replaces what was recorded, with its history; what lasts in the same text goes into the wiki: the PO never sorts. "do not save" saves nothing of the message, nor of what follows on its topic | `po-kit-update-project` |
| "where do we stand on…", "tell me about…", "what was decided, and why?" | answers from the register, the notes and the wiki: progress, decisions and why, promises, risks, history, technical details, with their sources, and says what none of them holds. Also which projects lack an approval (the governance checklist) and what shows progress on the PO's objectives (the objectives evidence, which names no person); a comparison or an analysis the PO asks for becomes a page of the wiki | `po-kit-ask-about-project` |
| "rank my projects" | proposes the scores that lack, each with its reason, and once the PO accepts them writes the ranked portfolio | `po-kit-rank-projects` |
| "weekly" | says when the news was last read if it was not today, and offers a daily first; then writes the weekly synthesis for the sponsor, in the sponsor's language, checks every claim against the register, and leaves it as a mail draft when the mail connection can; then the presentation for the PO's weekly, one project at a time, and the PO's private notes beside it, both bound to the register as it stood | `po-kit-prepare-weekly` |
| "steering committee" | drafts a slide deck for a steering committee of the calendar, from the register, for the PO to present and print to PDF | `po-kit-prepare-steering-committee` |
| "reword ticket…", "create a ticket", "split ticket…", "draft the tickets from this note" | proposes ticket texts and splits; changes the tracker only after the PO approved each exact text with its approval code | `po-kit-write-tickets` |
| "check the backlog", "order the backlog" | names the tickets not ready for a refinement near, the duplicates, the stale ones and those a decision contradicts, or suggests an order for the top; it changes nothing | `po-kit-review-backlog` |
| explains how something works, or corrects it; "take in my older notes", "take in my older wiki" | writes it in the wiki at once and gives one line that says so. The older notes and an older wiki come in five at a time, the most recent first, until the PO stops; the originals are neither changed, moved nor deleted, and the first daily after the update offers it, once | `po-kit-add-to-wiki` |
| "how does a release go out?", or who decides something, or what a term means | answers from the wiki, with the page and its date, or says that the wiki does not know, in any conversation | `po-kit-ask-wiki` |
| "check the wiki" | rereads the wiki, which a daily offers once a week: repairs links and pages on the same thing, looks again at each statement that went, and brings the PO three doubts at most, each with its sources and the answer it recommends | `po-kit-check-wiki` |
| "forget that" | shows exactly what it would take out of the wiki and its raw sources, does it once the PO says yes, then says what still holds it: the history, the earlier backups, and the records of the register, which it offers to correct | `po-kit-forget-information` |
| "help", "which folder do I open", "report a problem" | shows the help card, one screen that names every skill, in the workspace's language; answers; or writes a problem report | `po-kit-help` |
| "show me on an example", "delete the example" | holds the PO's tour on fictional work, with a small wiki to put questions to, in a practice workspace apart from their own, which stays as it is; deletes that folder once the PO says yes | `po-kit-help` |
| "set up my own PO workspace" | for a PO who only took the example, who can also just say "daily": asks what the installation has not asked yet, makes their workspace and holds their first daily | `po-kit-help` |
| "connect my calendar", "my working hours are…", "change a setting" | connects a tool, for reading only; changes the hours, the place of the backups, or whether the remarks about people are kept | `po-kit-change-settings` |
| "update", "backup", "restore" | installs the new version, makes a backup, or goes back to one. Before a restore and an update, it says what they change and waits for the PO's yes | `po-kit-update-and-backup` |

A request a colleague sends the PO, whatever it is about and in any source, becomes a project at once with an intake card (the problem, who asks, the expected gain, whether the work changes and the clearance), and with the mark when the PO names one: the answer, yes or no with its reason, to the one question the PO names under `mark` in `settings.json` for every project, as "Uses patient data", shown beside the score in the ranked portfolio and the steering pack. The mark is to check, never legal advice. A workspace an earlier kit made, whose projects hold AI Act marks, keeps them through the migration: its mark is named "AI Act high-risk", and the kit's former guidance on judging it is added to the end of the PO's `workspace-context.md`; a project's data needed, which the card no longer asks, becomes a line of its notes.

## What the agent remembers

The PO explains something once. What lasts of it (how things work, who decides what, what a term means, why something was decided) goes into the wiki, a set of linked pages. What moves (a status, a date, who owes what) goes into the register only.

- **No page is offered for approval.** The agent writes the pages alone and gives the PO one line, as "Added to the wiki: the architects meet on Thursdays." A correction by the PO replaces the old statement on every page that holds it.
- **What a page rests on is kept whole, as it was received**: the PO's own words, their notes, the documents they hand over, and each mail, chat message, ticket or document within the watch lists that led to something. **These messages are copied whole, colleagues' included**, so that the proof stays when the original is deleted. One that led to nothing is not copied. A password or an access key is cut out of a copy, and a note in brackets stands in its place. The copies are in the workspace, and in its backups (below).
- **The PO can take it back.** "Do not save" keeps a message, and what follows on its topic, out of everything. "Forget that" removes something from the pages and from what they rest on, once the PO said yes to exactly what goes; the workspace's history and the earlier backups still hold it, and the agent says so.

## What the agent may and may not do

- **It reads; the PO acts.** Mail, chat and documents, spreadsheets included, are only read. Outside the workspace the agent writes a mail draft, and what the next two points allow in the calendar and the tracker. Nothing starts by itself: no collect, session or booking begins without a word from the PO.
- **The calendar: what the agent booked, and the invitations the PO approved.** Asked once, apart from connecting the calendar, the PO may let their yes to a day plan book its work blocks. They are for the PO alone, but colleagues who may see the details of the calendar read their titles. A second offer, made once too, blocks the first and the last hour of the day with two private events that repeat from Monday to Friday; when the PO's hours change, the agent asks before it moves them. It moves or deletes only what it booked. When the PO stops it, it says what it booked that still stands there and offers once to take it out; a restore never brings their yes back. It invites other people one invitation at a time, once the PO approved the exact text with a code, and never moves, cancels or answers a meeting with other people.
- **The tracker: one change at a time, approved with a code.** The agent may create a ticket or reword its title, description or acceptance criteria. It shows the exact text with a 6-character approval code; the change is applied only when the PO gives that code back in a later message. The register tool refuses any close, delete, reopen, move, or change of status, assignee, estimate, sprint or priority. Without a tracker connection that may write, the PO pastes the text.
- **No judgement of people.** Nothing about a person's performance or career is recorded, and the agent says when it left such a remark out. A PO who needs these notes can lift this for their wiki alone, by a line of their own rules that they read and accept first: they are then in the backups, and the agent shows them only when the PO asks about that person. A backlog alert is about the ticket, never about who works on it.
- **Facts and guesses are kept apart.** What someone said is `reported`; what the agent reads into it is `hypothesis`. Every record keeps its source.
- **Only the watch lists are read.** Each project has a watch list: people, keywords, chat channels, tracker projects. The agent searches the sources for them and opens only what the search returns. A document is searched by the keywords alone, never by a person; the older ones, which no daily reads, are offered once per project, ten names at most, and the agent opens only those the PO picks. It never lists a source's folder, since the names alone can be private. The calendar folder is the one exception: the daily and the day page may list it.
- **Values of benefits are stated by a person**, with their source. The agent never measures or estimates one.

### The chat rule

Decided by the owner on 2026-11-13, replacing user story 32 of the tranche 2 spec (#16, #20):

- A channel or group chat is read when a watch list names it.
- **A one-to-one chat with a person on a watch list is read in full.**
- **Any other one-to-one chat is searched only for the projects' keywords**, and only the messages that hold one are used, not the rest of the conversation.
- A one-to-one message that matches nothing is never opened, quoted, recorded or mentioned, nor the name of its conversation.

The rule lives in `routines/po-kit-collect-sources.md` and is proven by the `collect-chat` scenario.

## How the sources stay set up

The PO never has to remember to set up a source:

- **Each entry of a watch list is read on its own**, from where it was last read. A new entry is read seven days back, and how far a source was read never moves backwards.
- **Each search a connection makes has its own dated proof.** A connection that answers proves no search: a search never proven, or proven unsupported, is not made, never replaced by a wider read, and the source is said not covered. A folder of exported files needs no proof.
- **What the agent reads suggests new ways to follow a project**: a person, a keyword, a ticket, a queue, a channel. Each suggestion waits for the PO's yes in the daily review, and says when following a person opens their one-to-one chat with the PO. One refused is not offered again.
- **A project with nothing to follow becomes a set-up question** for the daily review, and the day page counts them. A question nobody can answer yet is asked again a week later.

The agent can only spot what it may already read: the PO's notes, what the PO says, the calendar, and what the watch lists match. Start each project with its name and code name as keywords and the people already known.

## The PO's files

`settings.json` bounds what a record may say and tunes the views: the organisation's gates and the PO's objectives (adapt both to your organisation: the governance checklist and the objectives evidence follow them), the clients your projects serve, when you want to tell them apart, the kinds of task, working hours, the hours the day page shows, the time kept free of planned work at both ends of the day (an hour each in a new workspace), the "start soon" margin, the words that mark a steering committee or a refinement session in a meeting title, how stale a ticket may get, the sponsor and the languages. `timezone`, a time zone name as Windows writes it (`Romance Standard Time`) or by its usual name (`Europe/Paris`), puts every hour the views show in the PO's time zone, whatever offset a source gave. `project_folders`, empty by default, ties each of the PO's project folders to one project: a session the agent starts in one writes to that project only.

`connections.json` says how each source (`notes`, `mail`, `tracker`, `chat`, `calendar` and, once connected, `documents`) is read on this machine:

- `{ "mode": "off" }`: not read;
- `{ "mode": "folder", "folder": "exports/mail" }`: read from exported files;
- `{ "mode": "connector", "connector": "<name>" }`: read through a connector the agent knows, for reading only but for what follows. `"drafts": true` on mail lets the agent leave the weekly synthesis as a draft; `"writes": true` on the tracker, set by the PO alone, lets it apply approved changes; on the calendar, set by the PO's answer to the agent's question, it lets it book their work blocks. The approval code is checked before any write in the tracker (`backlog ready`); only a real `true` counts.

A tool of another kind, such as the organisation's designs, is no source: it goes in the list `on_request_tools`, as `{ "tool": "<name>", "what": "the organisation's designs" }`, and the agent reads it only when the PO asks. The agent finds and sorts the tools it is connected to by itself, from their names and descriptions, and fills in `connections.json` for those the PO picks.

## Install

The PO types no command. They paste this sentence into their agent, on Windows or on a Mac:

> Install the PO Kit from https://github.com/adrien-mounier/po-kit and follow its install page. Ask me before you install anything on my computer.

What to expect:

- **One message of questions.** Four to answer: may I install what is missing, is this folder fine for your workspace, English or French, and do you start with notes, with an example or with a backup to bring back. Three to skip in a word: your working hours, a place for a daily backup, and which of your connected tools the agent may read.
- **Nothing is installed before the yes.** The kit needs two programs, `uv`, which fetches Python too, and Git. The agent installs the missing ones from their official source, for the PO's account alone. On a Mac, Apple opens a window of its own for Git. The agent may also show the PO a confirmation to accept, for a command or for a file it writes in its own skills folder.
- **A first daily right away**, in the same conversation, in about 15 minutes: the PO's projects, a day plan they agreed, their day page, and a card of what they can say next.
- **From the next day**: open a new conversation in the folder "PO workspace" and say "daily", or "weekly". See [which folder to open](#which-folder-to-open).
- **An install that stops goes on**: "continue the install" takes it up without asking the same questions again.
- **A computer that refuses**: the agent stops, writes a short message for the IT team, and installs none of the kit.

The PO can ask the agent to remove the kit at any time: their workspace stays where it is.

### Which folder to open

| The PO wants to | They open a new conversation in |
|---|---|
| hold their daily or their weekly, note something, ask a question | **PO workspace**, the folder the kit made at the install |
| work on one project alone, once its folder is tied to a project | that project's folder |

"daily" works from any other folder too: the kit finds the workspace by itself. In a project's folder, it covers that project alone, and says so. The folder "PO Kit" is the program: nobody needs to open it. Neither of the kit's two folders is to be moved or renamed.

**If you are the agent**, read the install page, [INSTALL.md](INSTALL.md), whole and word for word, and follow it: `https://raw.githubusercontent.com/adrien-mounier/po-kit/main/INSTALL.md`.

## What the installer does, and the update

The agent runs the installer, `workspace-template/tools/install.py`, whose head gives its options. It needs `uv` and Git and never installs either itself: without them, or with a Git that does not answer, as on a Mac without Apple's developer tools, it stops, says so and installs nothing.

A new or empty folder becomes a workspace, in the language given (English without one) and in the computer's time zone; an update changes neither. Where git knows no name to commit with, the workspace gets a neutral one, for itself alone: the machine's git settings are never touched. A new workspace is refused in a folder synced to OneDrive, iCloud, Google Drive or Dropbox, where the PO's data would be copied and the synchronisation can damage its history; the update of one that is there goes on, with a warning. One in the clone itself is refused too, since the clone goes when the kit is removed. Run again, it replaces only what the kit owns: the tools, the routines and their references, the workspace rules; never the PO's data. A routine or a reference it installed and the kit no longer ships is removed from the skills folder; the PO's own skills stay as they are. It records where the workspace, the clone and the skills folder are, so that a session started in any folder finds the workspace. It ends by running one Python tool of the workspace once.

A workspace made by an earlier kit, its settings older than format 2, is then moved to the kit's new shape by the migration: once, only when the register and the files it writes, as the settings, have no unsaved change, the agent's open questions aside (otherwise the update stops with the reason and changes nothing), all or nothing, in a commit of its own after the update's, and it prints what it moved. When it fails, the update is undone too, so that the workspace keeps working with the kit it had. A second update finds nothing to move.

From a workspace, the agent does the update itself, once the PO says yes: `update` copies the workspace first, brings the clone to the latest release and runs its installer. The daily looks for a release once a week at most, by asking this repository for its tags and nothing else, and offers it at its end, in one line. A clone that holds changes of its own is refused and left as it is; an update that fails is undone, in the clone, the workspace and the skills folder, and one that was stopped halfway is finished by the next.

A backup, one file a day in the folder the PO chose, is not encrypted. It holds the whole workspace, the messages the agent copied for the wiki included, so the PO's employer must accept that folder; the PO is told so before the first copy goes in. The exported mailboxes, chats and trackers are left out.

On a new computer, a workspace comes back from one of its backups with `workspace-template/tools/restore.py`, run from the clone: given the folder of the backups it lists them, given one it says what comes back, and it then creates the workspace and installs the routines. The head of that file gives the command.

## Tests

- **The kit's tests**, free, from the root of the kit: `uv run --no-project --python 3.12 python -m unittest discover -s tests`, or one file of them with `-p test_<name>.py` at the end. A test file is any `tests/test_*.py`; `tests/helpers.py` gives a test a temporary workspace.
- **The comparison with the work machine's export**, not part of the run: `uv run --no-project --python 3.12 python tests/compare_export.py <export folder>` installs the kit into a temporary folder and says, for each file the export installed, whether the install gives it the same, different for a reason listed in `tests/export-comparison.tsv`, different for no listed reason, or not at all.
- **The scenarios** run the real agent on a fictional workspace and check the facts it leaves; they cost money. `uv run --no-project --python 3.12 python scenarios/run.py -Agent "<command>" [scenario ...] [-Keep]`. The header of `scenarios/run.py` gives the command used on the build machine. A routine counts as proven on a machine when its scenarios pass there.
- **The comparison of the wiki with the original** has an agent build a wiki from some thirty fictional sources, then asks it fifteen questions whose answers are known; it costs money. The head of `comparison/compare.py` gives its command.

## Where the decisions are

The specs and tickets are this repository's GitHub issues: tranche 1 (#1, the register, collect, weekly synthesis and check), tranche 2 (#16, the morning secretary), tranche 3 (#17, the portfolio and steering pack), tranche 4 (#18, the backlog), tranche 5 (#38, the governance checklist and objectives evidence), tranche 6 (#41, source readiness), the designs of the day page (#43) and the weekly presentation (#44), the plan to release the kit (#45), its step 2 (#46, the daily, capture, context, the day page, the weekly presentation and the source set-up brought in from the machine where the kit runs every day) and its step 7 (#158, the documents, the day booked in the calendar, the work sessions). Open work carries the `ready-for-agent` or `ready-for-human` label.
