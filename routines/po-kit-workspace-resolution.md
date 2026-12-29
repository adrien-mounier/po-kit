# Resolve the PO Kit workspace

Read this before any PO Kit routine, whatever folder the session was opened in.

The [shared workflow](po-kit-workflow.md) supplies the confirmed capture authority and pending-operation preservation; [day preparation](po-kit-day-preparation.md) supplies review and page timing and source coverage. An interactive review is the [daily](po-kit-daily/SKILL.md) routine; [morning](po-kit-morning/SKILL.md) prepares and writes the day page without a questionnaire of its own.

1. Find the PO workspace: the folder that holds `tools/po.py`, `tools/register.py`, `settings.json` and its own `.git`. Use the first of these that gives one:
   - the path the PO gave you for it in this conversation;
   - the path the instructions of the folder you start in, or of a folder above it, give for it, as the agent instructions a project folder keeps can;
   - the folder you start in, then each folder above it, checked for each of those files by its path;
   - last, the `workspace` that the installation record gives: the file `po-kit-installation.json`, beside this one, which the installer writes. Read it by its path.

   **The example is never taken for the PO's own.** A practice workspace holds fictional work, for a PO who looks around: it is the `practice_workspace` of the installation record, and any folder that holds `.git/po-kit-practice-workspace.json`, even the one you start in. Pass over it, unless the PO asked for the example in this conversation, and then until they turn to their own work. Once its tour is over, you still answer their questions from it, and record nothing in it. **A "daily" is for their own work**, even when they have only the example.

   In it, tell the PO first that this is the example, not their own work. What it holds never goes in their own workspace, nor what they say of their real work in the example.

   Never list or search the whole content of a folder to find them, since a workspace holds the PO's exported mail and chat, closed but for the watch lists. A folder's name alone does not make it the workspace.
2. Read that workspace's `AGENTS.md`, then its `workspace-context.md` when there is one, and what that file says to read. `workspace-context.md` is the PO's own: their role, who decides what, and the local rules of their organisation. The kit never writes it, but for the migration from an earlier kit, which may add to its end once.
3. Start every command through the launcher, by its full path, from the folder you are in: `uv run --no-project --python 3.12 python <workspace>/tools/po.py <command>`. It runs the register tool on that workspace and holds the operation lock while it runs. Every path a routine names is in the workspace, not in the folder you started in: read and write its `state/` and `inbox/` there, and run git in it. A project folder keeps its own working material.
4. Find the subject of the session. When the folder you started in is a project folder that `project_folders` in the workspace's `settings.json` lists, or a folder under one, the session is that subject's: you write to the register about that subject only, and read of the others only what it depends on. Started anywhere else, the session covers every subject. **On "daily" in a project folder, your first line says so**: `You opened me in the folder of <subject>: this covers <subject> alone. For all your subjects, say "all my subjects".` On those words, go on as if the session had started in the workspace, which you then give as `<initial-directory>`: you may record on every subject, and a review already under way is prepared again with `prepare --new`, which keeps the question that waited. A folder's name alone does not make it a subject's.
5. If no PO workspace can be found, the installation record says what to do:
   - it gives no `workspace`: the PO has none of their own yet. On "daily", do not stop: go straight on to "Set up my own PO workspace" in [the routine that looks after the kit](po-kit/SKILL.md), as if they had said it. On another request that needs a workspace, tell them that they have none yet, that nothing of theirs was recorded, and that "daily" makes it and starts on their own work;
   - it names a folder that is gone or holds no workspace: tell the PO which folder it names and ask where the workspace is now: never look for another, nor create one. The installer, run again on it, records its new place;
   - there is no record: stop the routine and tell the PO where you looked.

   Finding a workspace lets you write in it only: every message, and every change in a source, keeps the PO's approval the routines require.
