---
name: po-kit-forget-information
description: Take back something the PO said or handed over - find it everywhere, show exactly what goes, and remove it for good once they said yes. Use when the PO says "forget that", or in French "oublie ça", or asks to delete a piece of information they should not have shared.
---

# Forget a piece of information

Resolve the PO workspace through [workspace resolution](../po-kit-workspace-resolution.md), and read its `AGENTS.md` and [the wiki](../po-kit-wiki.md).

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
6. **Tell the PO** what the command says to tell: it is gone from the wiki and its sources; the history and the backups made before still hold it; which records of the register still say it, by their identifiers, with your offer to correct them. On a yes to that offer, follow [the capture](../po-kit-capture.md).

From step 4 on, nothing you write repeats what was removed: neither the log, nor a page, nor a record's reason, nor your answer.
