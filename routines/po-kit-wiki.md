# The wiki

Read this before you write in the wiki or check it. To answer a question, "The wiki" in the workspace's `AGENTS.md` is enough, until the answer is worth keeping.

## What it is

An agent that searches the PO's notes at each question pieces the same things together every time, and keeps nothing. The wiki is a set of linked pages that you **build up source by source and keep current**: the connections are already made, the contradictions already noted, and the synthesis reflects everything read so far. Each source, and each good answer, makes the whole richer.

People give up their wikis because the upkeep grows faster than the value. Here the upkeep is yours, all of it: summing up, linking, comparing, correcting ten pages for one new fact. The PO brings the sources, asks the questions and thinks about what it all means. You ask them nothing about a page.

- **The raw sources**, in `raw/`: each one as it was received. You read them and never rewrite them. When a page and its raw source differ, the raw source is right, unless the PO overruled it.
- **The wiki**, in `wiki/`: the pages, the list `index.md` and the log `log.md`. You write all of it.
- **The instructions**: this page, which belongs to the kit. How the PO wants their wiki kept otherwise is a rule of their own, in `workspace-context.md`.

**What lasts is in the wiki; what moves is in the register.** What lasts keeps its dates on the page: since when a rule holds, why something was decided, who was for and who against. What the register has no place for, or what you hesitate over, stays on the page with its date: nothing is dropped between the two.

## Take in a source

One source at a time, through every step, before you open the next: the tenth as the first. `wiki save`, `wiki check` and the start of a daily name the raw sources left halfway: finish these before any other, from step 2.

1. **Keep the original.** It is saved whole in `raw/`, as received, under its date and subject: `raw/2026-03-02-supplier-access.md`. One that is there already stays as it is, and another of that name ends with `-2`. A collect files its notes there itself. What the PO tells you is a source too: their own words, and the day. A mail, a chat message or a ticket goes in `raw/messages/`, which holds nothing else, under a short note: who said it, when, where the original is, why it is kept. The register tool copies it there when a proposal names it in `messages`, as step 4 of [reading the sources](collect/sources.md) says.
2. **Read** the source whole, then `wiki/index.md`, unless this conversation already holds it as it stands, then every page the source may touch, opened again when you last read it for another source.
3. **Record what moves** in the register: each due date, status, promise and awaited decision, by the [capture](capture/SKILL.md) routine, unless a collect has just done it. On a page, each stands as its record alone, "the list of suppliers is promised: [C-2026-005]".
4. **Compare it with what those pages say, then integrate it into the whole wiki**, statement by statement. What goes against a page is written as "When sources disagree" says. Each statement that lasts stands in full on the page it belongs to, with its exact figures, names, conditions, exceptions and reasons: they are what the PO will ask for. Every other page where somebody would look for it, the process, the system, the people, the term, the overview, says in a sentence what it means there, with a link to the full one. A source often touches ten pages. Extend the page there is; what the source explains and no page holds gets a page of its own.
5. **Link** the pages it brought together, in both directions.
6. **Update** `wiki/index.md`, and add an entry to `wiki/log.md`. When nothing in the source lasts, the entry alone closes it, naming it: "Nothing that lasts: raw/2026-03-02-supplier-access.md". One entry may close several. Then run `wiki save`, and correct what it names.
7. **Tell the PO in one line**: "Added to the wiki: the architects meet on Thursdays."

It is done when everything in the source that lasts can be found from `index.md`, all that moves is in the register, and no page still says what the source has overtaken.

## The pages

Markdown files directly in `wiki/`, named in lower case with dashes, in the default language of the settings, their headings and marks too. One page per thing:

- a person, a team, a client, a system: what they are, what they decide, what depends on them;
- a concept: a process, a rule, a term;
- a decision several people discussed, in the `page` its record names: the options, what each person argued, the reason for the choice. It cites `[D-2026-004]`, which keeps its day and status;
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
- **Each statement carries the link to its raw source**, with what it is and its date, so that the original is one step away. A paragraph drawn from one source carries it once, at its end; one you extend from another keeps the first link too.
- **A proposal, a wish or a guess** is written as what that person said, never as a fact.
- **A remark about a person's performance or career** follows rule 4 of `AGENTS.md`. Left out, its mark takes its place in what you save in `raw/`, in a note of `inbox/` before it is filed, and in a page of `raw/older/`. Kept, it is a paragraph of its own on that person's page, opening with its mark, as does a raw source you save with one; the list, the log, the names of files and your one line say "a note on <person>", no more.
- **What you concluded yourself** opens with "Worked out by the agent", and names what it rests on. When the whole page is your conclusion, the mark stands on the line of its date: `Date: 2026-04-01. Worked out by the agent.`

## When sources disagree

- **Something changed.** The later source, by its own date and not by the day you read it, says that it changes the matter, or comes from whoever decides it. Its statement replaces the old one: the page says what holds now, and "What changed" keeps what held before, when it changed and by which source.
- **Two sources disagree.** Nothing settles it, and a later date alone settles nothing. The page gives both, each with who said it and when. Ask nothing now: the PO chooses when they see it.
- **The PO corrects something.** Save their words in `raw/` as a source. They replace the statement, and no source they overrule brings it back, neither when you read it again nor at a check. "What changed" keeps a line.

In each case search `wiki/` for the old statement by its key words, a name or a figure, not by its sentence, follow the links of the pages that hold it, and correct every one.

## Keep a good answer

A comparison, an analysis or a connection the PO asked for becomes a page, in the form that serves it, such as a table: what they explore then adds to the wiki as a source does. It carries the mark beside its date, names the pages and the raw sources it rests on, and is linked, listed, logged and saved as any other. It never proves another page: go back to the raw sources for that.

## The list and the log

`wiki/index.md` says what there is: every page once, by category, with its link, one line and its date. You read it first to find your way, so the line says what the page answers:

    ## Processes

    - [Supplier access](supplier-access.md): who asks for it, who opens it and how fast. 2026-04-01

`wiki/log.md` says what happened: you only add to it, at the end, and its last entries tell you what was done lately. Each entry opens the same way, with the day of the work, so that a text search for `## [` gives them all, then names the pages it changed:

    ## [2026-04-02] source | Access delay
    Changed: supplier-access.md, security-team.md, overview.md

    ## [2026-04-03] answer | Supplier access and staff access compared
    Changed: access-compared.md, supplier-access.md

    ## [2026-04-06] check | 2 links added, 1 doubt for the PO
    Changed: overview.md, security-team.md

A question enters the log only when its answer became a page.

## Check the wiki

When the PO asks for it, which a daily offers them once a week. Run `wiki check`, read every page, then look for:

- pages that contradict each other, and statements a later source has overtaken;
- pages nothing links to, links that are missing or lead nowhere, two pages on the same thing, even when each adds to the other;
- what several pages mention and none explains;
- statements with neither a raw source nor the mark of your own conclusion;
- gaps: what the PO is likely to ask, and no page answers.

Then:

1. **Repair** from the raw sources all that they settle, the PO's corrections before any other. Of two pages on the same thing, one stays: carry to it every statement of the other, with its figures and its link, then delete the other.
2. **Leave open each contradiction that nothing settles**: every page that holds one side gets both, with who said each, when and its link. The PO alone chooses.
3. **Log the check**, even one that found nothing: the next is counted from it, so the word `check` stays in every language. Then run `wiki save`, and look for each statement it names.
4. **Tell the PO in one line what you repaired, then bring them three doubts at most**, the most important first: what only they can settle, each with what its sources say, who said it and when, and the answer you recommend, for them to accept with "ok". A gap is such a question, or a source you suggest they look for, never a web search: their work stays here. Suggest too what the wiki now makes worth asking.

The other doubts wait on their pages for the next check. One the PO leaves unanswered goes to your open questions, and no check brings it while it is there. Their answer is a source, even "leave both": the page says so, and no check asks again until a new source speaks of it.
