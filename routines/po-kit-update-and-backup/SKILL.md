---
name: po-kit-update-and-backup
description: Install the new version of the kit, make a backup of the PO's workspace, or bring it back as an earlier backup holds it, each after the PO's yes when it changes their work. Use when the PO says "update", "backup" or "restore", or in French "mise à jour", "sauvegarde" or "restaurer".
---

# Update and back up

Resolve the PO workspace through [workspace resolution](../po-kit-workspace-resolution.md), and read its `AGENTS.md`: the headings named below are there, and hold the rules of each command. Then do the one thing the PO asked. **When they said only its word, that is the request**: act on it, without asking what they mean.

Unless a line below says otherwise, give the PO all that a command prints, line by line, in their language: neither summed up nor cut, and nothing about their workspace that it does not say. What it tells you to do or to run is for you. When it refuses, its reason is your answer, as in a practice workspace, which refuses the backup, the restore and the update.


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
