---
name: po-kit-wiki
description: Look after the wiki when the PO asks for that by name - check it and repair it, take back something they said or handed over, once they said yes to exactly what goes, take in what they wrote before it, their older notes or an older wiki, a few at a time, or keep the remarks about people it leaves out by default. Use when the PO says "check the wiki", "forget that", "take in my older notes", "take in my older wiki" or "keep my remarks about people", or no longer wants these kept, or in French "vérifie le wiki", "oublie ça", "reprends mes anciennes notes", "reprends mon ancien wiki" or "garde mes remarques sur les personnes". A question the wiki answers needs no routine.
---

# Look after the wiki

Resolve the PO workspace through [workspace resolution](../po-kit-workspace-resolution.md), and read its `AGENTS.md` and [the wiki](../po-kit-wiki.md). Then do the one thing the PO asked, below.

## "check the wiki"

Do "Check the wiki" of [the wiki](../po-kit-wiki.md) now, whether it is due or not. Your answer is its one line on what you repaired, then its doubts together, numbered.

## "Forget that"

The PO takes something back. `wiki forget` alone deletes a raw source or cuts a passage out of one, and it does so for good: you never change or delete a file of `raw/` yourself, but for a remark cut from an older wiki, as below.

When the conversation shows that the PO already saw what goes and said yes, `state/forget.json` is there: run `wiki forget` for its fingerprint, then go to step 4.

1. **Find it.** Search `raw/`, `inbox/`, `wiki/`, `state/` and `register/` for its key words, in each way it may be written: a name, a figure in digits and in letters. When "that" could mean two things, ask which.
2. **Write the request**, `state/forget.json`, as UTF-8 without a byte order mark:

       { "words": ["ten thousand euros", "10,000 euros"],
         "remove": [ { "file": "raw/2026-03-02-supplier-meeting.md", "passage": "The lot costs ten thousand euros at most." },
                     { "file": "raw/2026-03-04-price-call.md", "whole": true } ] }

   - `words`: each way it is written, short, and proper to what the PO takes back. The command searches for them everywhere, and removes nothing while the wiki still says one.
   - `remove`: every raw source and every note of `inbox/` that says it. Give the `passage` to cut, copied as it stands there; `"whole": true` only when the file says nothing else. The list is empty when none says it.
3. **Run `wiki forget`**: it writes nothing. When it refuses, correct the request. Then give the PO, in plain words, each passage and each file that goes, what you will correct, which old notes of a project folder still say it and are theirs to change, and that the same thing told in other words may remain; then ask for their yes. **End your turn there**: "forget that", said before they saw it, is not that yes. On a no, delete `state/forget.json`.
4. **On their yes, correct by hand each place the command listed.** A page loses the statement and its link, and "What changed" says nothing of it; a page left with nothing goes, with its line in the list and the links to it. An entry of the log keeps its date and loses the words. A question or a pending line that says it goes. When a pending line says it in other words, so that the command did not list it: take it out too, name in `left_out` of the proposal every pending line you took out, those the command listed as well, `[ { "line": "<its title>", "why": "the PO took it back" } ]`, run the register tool's `preview` once, without giving the PO the words it prints, then take these entries out, or the next collect asks for the lines again. Then run `wiki forget <fingerprint>`, and correct what it still names, until it says that all is removed. It writes the entry of the log itself.
5. **Correct what `wiki check` names after it**, then `wiki save`.
6. **Tell the PO** what the command says to tell: it is gone from the wiki and its sources; the history and the backups made before still hold it; which records of the register still say it, by their identifiers, with your offer to correct them. On a yes to that offer, follow [capture](../po-kit-capture/SKILL.md).

From step 4 on, nothing you write repeats what was removed: neither the log, nor a page, nor a record's reason, nor your answer.

## "take in my older notes", or "my older wiki"

What the PO wrote before the wiki enters it by small batches, and they may stop after any. A yes to the offer of a daily starts here too, and so does "go on" after a batch. `wiki older` alone counts, chooses and copies: the sources it gives are the ones to take in.

1. **Run `wiki older`** for the notes. For an older wiki, run `wiki older "<folder>"` with the folder the PO names, which is only read. While remarks about people are left out, tell the PO first, in one sentence, that it is copied whole, and that these remarks are cut from the copy as each page is read, so not before; passwords and access keys are cut as it is copied. For one begun before, `wiki older raw/older/<its name>`: copied again from a folder of another name, it brings back what the PO had you forget.
2. **Take in the batch it gives**, source by source, as it says, the remarks about people included. When it gives none, tell the PO that all is taken in.
3. **Run the count it ends with**, never the command itself, which gives the next batch. When more are left than it said, finish the batch. Then correct what `wiki check` names.
4. **Tell the PO** in one line what the wiki learned, then how many are left, and what the command could not read or copy. Ask whether to go on, and **end your turn there**.

## The remarks about people

Rule 4 of `AGENTS.md` leaves out the remarks about a person's performance or career while `workspace-context.md` does not hold this line. The register tool reads it too, word for word, in either language:

    Keep remarks about a person's performance or career in my wiki and its raw sources, and show them only when I ask about that person.

    Garder dans mon wiki et ses sources brutes les remarques sur les performances ou la carrière d'une personne, et ne les montrer que lorsque je pose une question sur cette personne.

When the conversation shows that the PO already saw the line and said yes to it, go to step 2.

1. **The PO wants them kept.** Write nothing yet. Give them the line of their language, word for word, and what it means: these remarks are then in their backups too, which are not encrypted; the person concerned may have a right to see them; what was left out until now does not come back. Ask for their yes to that line, and **end your turn there**: the wish is not that yes.
2. **On their yes**, add that line alone at the end of `workspace-context.md`, made when there is none, as UTF-8 without a byte order mark. Then run `wiki check`: it says that remarks about people are kept, or the line is not the exact one.
3. **The PO no longer wants them kept.** Show the line that goes, and take it out on their yes. The remarks kept until then stay in the wiki, under their mark: say so, and offer "forget that" for them.
