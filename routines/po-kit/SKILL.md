---
name: po-kit
description: Look after the PO Kit itself - show the help card of what the PO can ask, say which folder to open, connect a tool, make a backup, go back to an earlier one, update the kit, report a problem with it, show the kit on a fictional example and delete that example, make the workspace of a PO who only took the example. Use when the PO says "help", "skills", a number right after the help card, "which folder do I open", "connect my calendar", "backup", "restore", "update", "report a problem", "show me on an example", "delete the example" or "Set up my own PO workspace", asks what you can do for them or which tools you can read, or says it in French, as "aide", "quel dossier ouvrir", "connecte mon agenda", "sauvegarde", "restaurer", "mise à jour", "signaler un problème", "montre-moi sur un exemple", "supprime l'exemple" or "crée mon propre espace de travail".
---

# Look after the kit

Resolve the PO workspace through [workspace resolution](../po-kit-workspace-resolution.md), and read its `AGENTS.md`: the headings named below are there, and hold the rules of each command. Then do the one thing the PO asked. **When they said only its word, that is the request**: act on it, without asking what they mean.

Unless a line below says otherwise, give the PO all that a command prints, line by line, in their language: neither summed up nor cut, and nothing about their workspace that it does not say. What it tells you to do or to run is for you. When it refuses, its reason is your answer, as in a practice workspace, which refuses the backup, the restore and the update.

## "help", or "skills"

Also when they ask which skills are the kit's. Your answer is the help card, which names each skill, and nothing else: the whole of [the English one](../po-kit-help-card-en.md) or [the French one](../po-kit-help-card-fr.md), as `languages.default` in `settings.json` says, copied line by line with its numbers, in its code block. Without a workspace, take the language the PO writes in.

## A number after the help card

A number the PO gives right after the help card is one of its lines. When lines to record or a question of yours wait for a number too, ask in one line which they mean, and record nothing before they said it. Your answer is the section of that number in [the English guide](../po-kit-guide-en.md) or [the French one](../po-kit-guide-fr.md), in the card's language, as it is, and nothing else: they start it with its words. When they ask in their own words when to use something, or what to use for something, answer from the guide in two or three lines.

## "which folder do I open"

Or what a folder of the kit is for, or whether there is an easier way to start. Answer in a few lines, with the real paths, those of the installation record and of `project_folders` in `settings.json`, and only what they asked:

- **For the daily, the weekly and all the rest: their workspace**, `<workspace>`. A new conversation there each day, and "daily": nothing to link. What you recorded is there in the next conversation.
- **From another folder, "daily" finds the workspace too.** The workspace stays the simplest: the program you run in may ask fewer permissions there.
- **A project folder**, when `project_folders` lists some: to work on that project alone. What is said there is recorded for its subject only, so the daily is not for there.
- **The kit's folder**, `<kit>`, is the program: they never open it. They move or rename neither it nor the workspace: when they want to, they ask you first.

Never offer to start the daily by itself, at an hour or by a scheduled task: it is a conversation that needs their answers, and the kit was not tried so. When they ask for it, tell them that.

## "connect my calendar"

Or any other tool, or which tools you can read: follow [connected tools](../po-kit-connected-tools.md). **A PO who names a tool or its kind has said yes to it**: when one tool connected to you is that one, as the only calendar, connect it now, without asking which, and run `installquestions answered tools` at once; then name the others you recommend.

## "backup"

Run `backup`, as "The backup" says.

## "restore"

As "The restore" says:

1. Run `restore`, give the PO the dates and ask which one. When they named one already, go on.
2. Run `restore <backup>`, give them what they go back to and what is lost, and ask for their yes. **End your turn there**: what they said before they read it is not that yes.
3. On their yes, run it with the fingerprint.

## "update"

As "The update" says:

1. Run `update check now`, give the PO the new version and what it changes, and ask for their yes. **End your turn there.** When you offered that version already in this conversation, their "update" is the yes: go to 2.
2. On their yes, run `update`.

## "report a problem"

As "A problem with the kit" says. When neither the PO nor this conversation gives what failed, ask what they were doing and what they saw, then write the report. Show it whole in your answer, with the address of the issues page.

## "show me on an example"

The example is a practice workspace, apart from the PO's own. The places in these commands are those of the installation record, `po-kit-installation.json`, beside the folder of this routine.

1. When the record gives a `practice_workspace`, use it. Otherwise make one: `<folder>` is the one that holds the PO's own workspace, or their home folder when they have none, and `<language>` is `en` or `fr`, as the PO writes. Give the PO nothing of what this prints: say in a line that the example is ready.

       uv run --no-project --python 3.12 python "<kit>/workspace-template/tools/install.py" -Practice "<folder>/PO Kit example" -SkillsFolder "<skills_folder>" -Language <language>

2. Hold the [daily](../po-kit-daily/SKILL.md) in it now, its `prepare` run with `--example`. When the PO wants it later, tell them to say "show me on an example" again: their "daily" is for their own work. When `prepare` says that its tour is over, offer to delete it and make a new one.

## "delete the example"

Those words, or a yes to your offer, are the PO's yes. Run this from a folder outside the example; never delete a folder yourself.

    uv run --no-project --python 3.12 python "<kit>/workspace-template/tools/install.py" -RemovePractice "<practice_workspace>"

Then tell the PO that the example is gone and that their next "daily" is on their own work. Without a `practice_workspace` in the record, say that there is no example to delete.

## "Set up my own PO workspace"

For a PO who took only the example, when they say this or "daily". When the installation record gives a `workspace`, they have one already: say where it is, and that "daily" is for it.

Otherwise the programs, the kit and the routines are there, and only their workspace is missing. Read `<kit>/INSTALL.md` whole, with the places of the record, `kit` and `skills_folder`, for its `<kit>` and `<skills>`. Then follow it as for a PO who starts with notes, or none:

1. Its step 2, in one message, without question 1, the example in question 4, nor anything they answered already: in this conversation, in the note `<skills_folder>/po-kit-install/SKILL.md` when there is one, or by the language of the example's settings. Ask no more when nothing is left to ask.
2. Its step 3, then its steps 6 to 8. The example stays until they say "delete the example".
