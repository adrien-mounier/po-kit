# The wiki

Read this before you write in the wiki or check it. To answer a question, "The wiki" in the workspace's `AGENTS.md` is enough.

## What it is

An agent that searches the PO's notes at each question pieces the same things together every time, and keeps nothing. The wiki is a set of linked pages that you **build up source by source and keep current**: the connections are already made, the contradictions already noted, and the synthesis reflects everything read so far. Each source, and each good answer, makes the whole richer.

People give up their wikis because the upkeep grows faster than the value. Here the upkeep is yours, all of it: summing up, linking, comparing, correcting ten pages for one new fact. The PO brings the sources, asks the questions and thinks about what it all means. You ask them nothing about a page.

- **The raw sources**, in `raw/`: each one as it was received. You read them and never rewrite them. When a page and its raw source differ, the raw source is right.
- **The wiki**, in `wiki/`: the pages, the list `index.md` and the log `log.md`. You write all of it.
- **The instructions**: this page, which belongs to the kit. When the PO wants their wiki kept another way, propose the exact line for their `workspace-context.md`, and add it once they said yes to that line.

**What lasts is in the wiki; what moves is in the register.** A status, a due date, who owes what: record it through the capture routine, and let the page name the record, as `[C-2026-005]`, without repeating it. What lasts keeps its dates on the page: since when a rule holds, when something was decided and why, who was for and who against. Whatever you leave off a page because it moves, you record: nothing is dropped between the two.

## Take in a source

One source at a time, through every step, before you open the next.

1. **Keep the original.** It is saved whole in `raw/`, as received, under its date and subject: `raw/2026-03-02-supplier-access.md`. One that is there already stays as it is. What the PO tells you is a source too: their own words, and the day. A copied message opens with a short note, set apart from its text: who said it, when, where the original is, why it is kept.
2. **Read** the source whole, then `wiki/index.md`, then every page the source may touch.
3. **Integrate it into the whole wiki**, statement by statement. For each one that lasts, find every page where somebody would look for it, and write it there: the process, the system, the people, the term, the overview. A source often touches ten pages. Extend the page there is; what the source explains and no page holds gets a page of its own. Keep the exact figures, names, conditions, exceptions and reasons: they are what the PO will ask for.
4. **Compare** it with what the pages already said: see "When sources disagree".
5. **Link** the pages it brought together, in both directions.
6. **Update** `wiki/index.md`, and add an entry to `wiki/log.md`.
7. **Tell the PO in one line**: "Added to the wiki: the architects meet on Thursdays."

It is done when everything in the source that lasts can be found from `index.md`, and no page still says what the source has overtaken.

## The pages

Markdown files directly in `wiki/`, named in lower case with dashes, in the default language of the settings. One page per thing:

- a person, a team, a client, a system: what they are, what they decide, what depends on them;
- a concept: a process, a rule, a term, a decision with its reasons and who argued for what;
- a comparison, or another answer worth keeping;
- a document handed over, minutes included: its summary. A message gets none: the note on top of its copy is its summary;
- `overview.md`: the synthesis. How the PO's work holds together, and what all the sources say once put side by side. Revise it each time a source strengthens it or puts it in doubt.

A page looks like this:

    # Supplier access

    Date: 2026-04-01

    The security team opens an access within five days of the signed form ([mail of the security lead, 2026-04-01](../raw/2026-04-01-access-delay.md)). The buyer asks for it, never the supplier, because the buyer answers for the contract ([supplier meeting, 2026-03-02](../raw/2026-03-02-supplier-access.md)). See [the security team](security-team.md).

    ## What changed

    - 2026-04-01: five days, in place of ten ([mail of the security lead, 2026-04-01](../raw/2026-04-01-access-delay.md)).

- **The date** is that of the page's latest source: it tells the PO how fresh the page is.
- **Each statement carries the link to its raw source**, with what it is and its date, so that the original is one step away.
- **A proposal, a wish or a guess** is written as what that person said, never as a fact.
- **What you concluded yourself** is marked "Worked out by the agent", with the sources it rests on.

## When sources disagree

- **Something changed.** The later source replaces the statement, later by its own date and not by the day you read it. The page says what holds now, and "What changed" keeps what held before, when it changed and by which source.
- **Two sources disagree and nothing settles it.** The page gives both, each with who said it and when. The choice is the PO's.
- **The PO corrects something.** Their word replaces the statement, and an older source never brings it back. "What changed" keeps a line.

In each case search the text of `wiki/` for the old statement, and correct every page that holds it.

## Keep a good answer

A comparison, an analysis or a connection the PO asked for becomes a page, in the form that serves it, such as a table: what they explore then adds to the wiki as a source does. It opens with "Worked out by the agent on" and the day, names the pages and the raw sources it rests on, and is linked and listed as any other. It never proves another page: go back to the raw sources for that.

## The list and the log

`wiki/index.md` says what there is: every page once, by category, with its link, one line and its date. You read it first to find your way, so the line says what the page answers:

    - [Supplier access](supplier-access.md): who asks for it, who opens it and how fast. 2026-04-01

`wiki/log.md` says what happened: you only add to it, at the end. Each entry opens the same way, so that a text search for `## [` gives them all, then names the pages it changed:

    ## [2026-04-01] source | Access delay
    ## [2026-04-03] answer | Supplier access and staff access compared
    ## [2026-04-06] check | 2 links added, 1 doubt for the PO

A question enters the log only when its answer became a page.

## Check the wiki

Once a week, in a daily, or when the PO asks. Look for:

- pages that contradict each other, and statements a later source has overtaken;
- pages nothing links to, links that are missing or lead nowhere, two pages on the same thing;
- what several pages mention and none explains;
- statements with neither a raw source nor the mark of your own conclusion;
- gaps: what the PO is likely to ask, and no page answers.

Repair from the raw sources all that they settle. Bring the PO three doubts at most, the ones only they can settle, each with the answer you recommend. A gap becomes a question to them, or a source you suggest they look for, never a web search: their work stays here. Suggest too what the wiki now makes worth asking.
