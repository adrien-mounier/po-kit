---
name: wiki
description: Look after the wiki when the PO asks for that by name - check it and repair it, take back something they said or handed over, once they said yes to exactly what goes, or take in what they wrote before it, their older notes or an older wiki, a few at a time. Use when the PO says "check the wiki", "forget that", "take in my older notes" or "take in my older wiki", or in French "vérifie le wiki", "oublie ça", "reprends mes anciennes notes" or "reprends mon ancien wiki". A question the wiki answers needs no routine.
---

# Look after the wiki

Resolve the PO workspace through [workspace resolution](../po-kit-workspace-resolution.md), and read its `AGENTS.md` and [the wiki](../po-kit-wiki.md). Then do the one thing the PO asked, below.

## "check the wiki"

Do "Check the wiki" of [the wiki](../po-kit-wiki.md) now, whether it is due or not. Your answer is its one line on what you repaired, then its doubts together, numbered. During a daily review, ask them one at a time, as its other questions.

## "Forget that"

The PO takes something back. `wiki forget` alone deletes a raw source or cuts a passage out of one, and it does so for good: you never change or delete a file of `raw/` yourself.

When the conversation shows that the PO already saw what goes and said yes, `state/forget.json` is there: run `wiki forget` for its fingerprint, then go to step 4.

1. **Find it.** Search `raw/`, `inbox/`, `wiki/`, `state/` and `register/` for its key words, in each way it may be written: a name, a figure in digits and in letters. When "that" could mean two things, ask which.
2. **Write the request**, `state/forget.json`, as UTF-8 without a byte order mark:

       { "words": ["ten thousand euros", "10,000 euros"],
         "remove": [ { "file": "raw/2026-03-02-supplier-meeting.md", "passage": "The lot costs ten thousand euros at most." },
                     { "file": "raw/2026-03-04-price-call.md", "whole": true } ] }

   - `words`: each way it is written, short, and proper to what the PO takes back. The command searches for them everywhere, and removes nothing while the wiki still says one.
   - `remove`: every raw source and every note of `inbox/` that says it. Give the `passage` to cut, copied as it stands there; `"whole": true` only when the file says nothing else. The list is empty when none says it.
3. **Run `wiki forget`**: it writes nothing. When it refuses, correct the request. Then give the PO, in plain words, each passage and each file that goes, what you will correct, which old notes of a project folder still say it and are theirs to change, and that the same thing told in other words may remain; then ask for their yes. **End your turn there**: "forget that", said before they saw it, is not that yes. On a no, delete `state/forget.json`.
4. **On their yes, correct by hand each place the command listed.** A page loses the statement and its link, and "What changed" says nothing of it; a page left with nothing goes, with its line in the list and the links to it. An entry of the log keeps its date and loses the words. A question or a pending line that says it goes. Then run `wiki forget <fingerprint>`, and correct what it still names, until it says that all is removed. It writes the entry of the log itself.
5. **Correct what `wiki check` names after it**, then `wiki save`.
6. **Tell the PO** what the command says to tell: it is gone from the wiki and its sources; the history and the backups made before still hold it; which records of the register still say it, by their identifiers, with your offer to correct them. On a yes to that offer, follow [capture](../capture/SKILL.md).

From step 4 on, nothing you write repeats what was removed: neither the log, nor a page, nor a record's reason, nor your answer.

## "take in my older notes", or "my older wiki"

What the PO wrote before the wiki enters it by small batches, and they may stop after any. A yes to the offer of a daily starts here too, and so does "go on" after a batch. `wiki older` alone counts, chooses and copies: the sources it gives are the ones to take in.

1. **Run `wiki older`** for the notes. For an older wiki, run `wiki older "<folder>"` with the folder the PO names, which is only read; for one begun before, `wiki older raw/older/<its name>`.
2. **Take in the batch it gives**, source by source, as it says. When it gives none, tell the PO that all is taken in.
3. **Run it again**: a source it gives a second time is not done. Finish it, then correct what `wiki check` names.
4. **Tell the PO** in one line what the wiki learned, then how many are left, and what the command could not read or copy. Ask whether to go on, and **end your turn there**.
