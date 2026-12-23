# Resolve the PO Kit workspace

Read this before any PO Kit routine, whatever folder the session was opened in.

The [shared workflow](po-kit-workflow.md) supplies the confirmed capture authority and pending-operation preservation; [day preparation](po-kit-day-preparation.md) supplies review and page timing and source coverage. An interactive review is the [daily](daily/SKILL.md) routine; [morning](morning/SKILL.md) prepares and writes the day page without a questionnaire of its own.

1. Find the PO workspace: the folder that holds `tools/po.py`, `tools/register.py`, `settings.json` and its own `.git`. Use the first of these that gives one:
   - the path the PO gave you for it in this conversation;
   - the path the instructions of the folder you start in, or of a folder above it, give for it, as the agent instructions a project folder keeps can;
   - the folder you start in, then each folder above it, checked for each of those files by its path;
   - last, the `workspace` that the installation record gives: the file `po-kit-installation.json`, beside this one, which the installer writes. Read it by its path.

   **The example is never taken for the PO's own.** A practice workspace holds fictional work, for a PO who looks around: it is the `practice_workspace` of the installation record, and any folder that holds `.git/po-kit-practice-workspace.json`, even the one you start in. Pass over it, but in two cases:
   - the PO asked for the example in this conversation, until its tour ends or they turn to their own work;
   - the record gives no `workspace`, and the PO says "daily": they are taking the tour on the example.

   In it, tell the PO first that this is the example, not their own work. What it holds never goes in their own workspace, nor what they say of their real work in the example.

   Never list or search the whole content of a folder to find them, since a workspace holds the PO's exported mail and chat, closed but for the watch lists. A folder's name alone does not make it the workspace.
2. Read that workspace's `AGENTS.md`, then its `workspace-context.md` when there is one, and what that file says to read. `workspace-context.md` is the PO's own: their role, who decides what, and the local rules of their organisation. The kit never writes it, but for the migration from an earlier kit, which may add to its end once.
3. Start every command through the launcher, by its full path, from the folder you are in: `uv run --no-project --python 3.12 python <workspace>/tools/po.py <command>`. It runs the register tool on that workspace and holds the operation lock while it runs. Every path a routine names is in the workspace, not in the folder you started in: read and write its `state/` and `inbox/` there, and run git in it. A project folder keeps its own working material.
4. Find the subject of the session. When the folder you started in is a project folder that `project_folders` in the workspace's `settings.json` lists, or a folder under one, the session is that subject's: you write to the register about that subject only, and read of the others only what it depends on. Started anywhere else, the session covers every subject. A folder's name alone does not make it a subject's.
5. If no PO workspace can be found, stop the routine and tell the PO where you looked. When the installation record names a folder that is gone or holds no workspace, tell the PO which folder it names and ask where the workspace is now: never look for another, nor create one. The installer, run again on it, records its new place. When the record gives no `workspace`, and the tour of the example is over or is not what the PO asks for, they have none of their own yet: tell them so, that nothing of theirs was recorded, and that `Set up my own PO workspace` is what to say next. Finding a workspace lets you write in it only: every message, and every change in a source, keeps the PO's approval the routines require.
