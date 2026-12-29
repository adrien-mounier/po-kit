# Install the PO Kit

For you, the agent of a PO who asked you to install the PO Kit, to continue its install, or to remove it. You do the work; the PO only answers. Read this page whole and word for word, never a summary of it: `https://raw.githubusercontent.com/adrien-mounier/po-kit/main/INSTALL.md`.

## Rules

- **Until the PO has answered step 2, only look**: install, download and write nothing.
- Run every command yourself. The PO types none: tell them in plain words, in their language, what you do and what you need.
- Never guess. What no command has shown you, check, or ask the PO.
- Stay within the PO's own account: no administrator rights, no change to the computer's Git settings, no protection switched off.
- `<home>` is the PO's home folder: what `echo "$HOME"` prints, whatever else you know of this computer. Write each path in full, with forward slashes, between quotes (`C:/Users/...` on Windows). A command runs as it is in Windows PowerShell, Git Bash and a Mac's shell, unless a system is named beside it.

## 1. Look

1. **The home folder**, `<home>`:

   ```shell
   echo "$HOME"
   ```

2. **Your skills folder**, `<skills>`, where you look for a user's skills:
   - Claude Code: `<home>/.claude/skills`, or `skills` in the folder that the variable `CLAUDE_CONFIG_DIR` names, when it is set;
   - Codex: `<home>/.agents/skills`; but `<home>/.codex/skills` when that one holds skills of the PO's, besides `.system`, and the first is not there;
   - another agent: the folder its documentation gives. When you cannot find it, ask the PO.
3. **What is already there.** With `<skills>/po-kit-install/SKILL.md`, an install stopped halfway: that note holds the PO's answers. Ask none of them again: finish this step, then go on from step 4, leaving out what is there already. Otherwise, with a `workspace` in `<skills>/po-kit-installation.json`, the kit is installed: say so, and that "daily" starts their day and "update" looks for a new version. Stop there.
4. **The programs.** On a Mac, start with this line. When it fails, Apple's developer tools are missing, and Git with them: do not start `git`, which would open a window of Apple's.

   ```sh
   xcode-select -p
   ```

   Then, on every system:

   ```shell
   git --version
   uv --version
   uv python find 3.12
   ```

   A program that does not answer is missing, once you have tried again with the line of "A program your session does not find", below.

## 2. Ask

Ask all of this in **one message**, each question on its own line, whole, in the PO's language, the optional ones marked, then **end your turn**. What is in italics is for you. Leave out question 1 when nothing is missing, and any they have answered already: when they have answered 1 to 4, ask nothing and go on.

1. May I install what is missing? *Name each program: uv, which runs the kit's tools; Python 3.12, which uv downloads; Git, which keeps the history of their work. Each comes from its official source. On a Mac, for Git, say that Apple opens a window of its own, to accept.*
2. Is `<home>/PO workspace` fine for your workspace? *It is a new or empty folder, in none that is synced to a cloud (OneDrive, iCloud, Google Drive, Dropbox).*
3. Which language: English or French?
4. Do you have notes to start with, shall we use an example, or do you have a backup to bring back? *For a backup: in which folder?*
5. (optional) Your working hours and lunch break?
6. (optional) Where should I keep a daily backup copy? It is not encrypted: whoever can open that folder can read it. *A folder that is already there.*
7. (optional) Which of the tools connected to me may I read? Your yes is for reading only. *List them from their names and descriptions alone, and open none: recommended (calendar, mail, tickets, chat, documents), useful when they ask (designs, code hosting, meeting transcripts), not recommended (server logs, databases, infrastructure, anything personal). Leave the question out when no tool is connected.*

Say that they can skip 5 to 7 in a word, that 1 and 3 are enough for the example, and 1, 2 and 4 for a backup. Say too that you may show them a confirmation to accept, for a command or for a file in your own skills folder: it is this install, and they can refuse any.

An optional question they leave is skipped: do not insist. When they leave another, ask that one again. On a no to question 1, stop: say what the kit needs, and that nothing was installed.

## 3. Keep the answers

As soon as they answer, write `<skills>/po-kit-install/SKILL.md`, as UTF-8. It is how a new session finds the install, and their answers, when the PO says "continue the install". Write it again only when an answer changes.

```text
---
name: po-kit-install
description: Continue the install of the PO Kit, which stopped halfway. Use when the PO says "continue the install" or "continue l'installation".
---
Read https://raw.githubusercontent.com/adrien-mounier/po-kit/main/INSTALL.md whole, or INSTALL.md in the kit's folder once it is there, and follow it. The PO's answers, never to ask again:

- Install what is missing: <yes, and which programs>
- Workspace: <folder>
- Language: <en or fr>
- Start with: <their notes, and where they are; no notes; the example; or the folder of their backups>
- Working hours: <hours, or skipped>
- Backup copy: <folder, or skipped>
- Tools to read: <names, or skipped>
```

## 4. Install what is missing

Only after their yes, and only what is missing.

- **uv, on Windows**, from PowerShell or Git Bash. It is uv's own line; what comes before `irm` lets it run when you were started from PowerShell 7.

  ```powershell
  powershell -ExecutionPolicy ByPass -c '$env:PSModulePath = $null; irm https://astral.sh/uv/install.ps1 | iex'
  ```

- **uv, on a Mac**:

  ```sh
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```

- **Git, on Windows**. When Windows asks for an administrator's password that the PO does not have, Git cannot be installed.

  ```powershell
  winget install --id Git.Git -e --source winget --scope user --silent --accept-package-agreements --accept-source-agreements
  ```

- **Git, on a Mac**. Tell the PO first that Apple opens a window, and that they accept there; then end your turn until they say it is finished.

  ```sh
  xcode-select --install
  ```

**A program your session does not find**, though it was just installed: put this line in front of each command, on the same line and followed by `;`, to the end of this conversation. In Windows PowerShell:

```powershell
$env:Path = "$HOME\.local\bin;$env:LOCALAPPDATA\Programs\Git\cmd;$env:ProgramFiles\Git\cmd;$env:Path"
```

On a Mac or in Git Bash:

```sh
export PATH="$HOME/.local/bin:$PATH"
```

Done when `git --version` and `uv --version` answer. When one cannot be installed, go to "When a program cannot be installed".

## 5. Get the kit

`<kit>` is the folder `PO Kit` beside the workspace, never in it: `<home>/PO Kit`, unless the PO chose another place. When it is there already, with this page in it, go on with the second line. When it is there without this page, a download was cut or the folder is the PO's: leave it, and take another name beside it, as `PO Kit 2`.

```shell
git clone https://github.com/adrien-mounier/po-kit "<kit>"
git -C "<kit>" tag --list "v*" --sort=-v:refname
```

The first line printed is the latest release: put the kit on it. When nothing is printed, there is none yet: leave the kit as it is.

```shell
git -C "<kit>" -c advice.detachedHead=false checkout -q <release>
```

**From here on, follow `<kit>/INSTALL.md`, from step 6**: it goes with the version you install.

## 6. Install the kit

One of these, as the PO answered question 4. The first run may take a minute, while uv downloads Python.

- **Notes, or none**:

  ```shell
  uv run --no-project --python 3.12 python "<kit>/workspace-template/tools/install.py" -Workspace "<workspace>" -SkillsFolder "<skills>" -Language <language>
  uv run --no-project --python 3.12 python "<workspace>/tools/po.py" check
  ```

- **The example**:

  ```shell
  uv run --no-project --python 3.12 python "<kit>/workspace-template/tools/install.py" -Practice "<home>/PO Kit example" -SkillsFolder "<skills>" -Language <language>
  ```

- **A backup to bring back**. The first line lists the backups. The second says what comes back from the one the PO chose: show it and wait for their yes. The third, with the fingerprint that the second printed, brings it back.

  ```shell
  uv run --no-project --python 3.12 python "<kit>/workspace-template/tools/restore.py" -Workspace "<workspace>" -SkillsFolder "<skills>" "<folder of the backups>"
  uv run --no-project --python 3.12 python "<kit>/workspace-template/tools/restore.py" -Workspace "<workspace>" -SkillsFolder "<skills>" "<backup>"
  uv run --no-project --python 3.12 python "<kit>/workspace-template/tools/restore.py" -Workspace "<workspace>" -SkillsFolder "<skills>" "<backup>" <fingerprint>
  ```

A refusal says why, and that nothing was installed. For a folder that is synced or not empty, ask the PO for another. For a skill of the PO's that has the name of a routine, name it: moving it is their choice.

Done when the command says that the kit is installed, or the workspace is back.

## 7. Put the optional answers in place

Not for the example. Read "The questions of the installation" and "The settings" in `<workspace>/AGENTS.md`, and do what they say for each of questions 5 to 7 that the PO answered. When a command gives words to tell the PO about their backups, they open your next message, that of step 8. A skipped one needs nothing: the kit asks it once more, another day. The time zone is the computer's: do not ask the PO about it.

**With a backup brought back**, their answers take the place of what it holds: they are newer than the backup. There, one they skipped changes nothing.

## 8. Start

1. You have just made or brought back a workspace of the PO's own: delete the folder `<skills>/po-kit-install`, always, even when they have the example too. You have just made the example alone: delete it as well, unless they also answered question 2, 5, 6 or 7, which "Set up my own PO workspace" will use.
2. Tell the PO in two or three lines that the kit is installed, where their workspace is, and what to do from tomorrow: open a new conversation in that folder and say "daily". There is nothing else to link or to choose. With the example alone, they have no workspace yet: say only that the example is ready. When you used the line of "A program your session does not find", add that they close and open you again once this conversation is over.
3. Go on at once, in this same turn, reading the file by its path. The install ends with the first question of what follows, not with a report:
   - **notes, or none**: asking for the install was asking for the first daily, so start it without waiting for the word. Hold it as `<skills>/po-kit-start-daily/SKILL.md` says, for about 15 minutes; the notes they gave are its notes;
   - **the example**: do step 2 of "show me on an example" in `<skills>/po-kit-help/SKILL.md`;
   - **a backup**: give them what the restore printed, say in a line which of their answers now stand in place of the backup's, and offer a "daily".

## When a program cannot be installed

The computer refuses, or an administrator is needed. Do not look for another way in. Stop: none of the kit goes on the computer. Keep the note of step 3, and give the PO this message for their IT team, in their language, with only the programs that are missing:

```text
Hello,
I would like to use the PO Kit (https://github.com/adrien-mounier/po-kit). It needs these programs, which I could not install on my computer:
- uv, which runs its tools: https://docs.astral.sh/uv/getting-started/installation/
- Python 3.12, which uv downloads: https://docs.astral.sh/uv/guides/install-python/
- Git, which keeps the history of my files: https://git-scm.com/downloads
The computer answered: <the error, on one line>
Could you install them for my account?
```

Then tell them that nothing of the kit was installed, that you kept their answers, and to say "continue the install" once the IT team is done.

## When something else fails

Correct the cause and run the step again. When you cannot, write the error as it was printed in `<home>/po-kit-error.txt`, then have the kit write a problem report:

```shell
uv run --no-project --python 3.12 python "<kit>/workspace-template/tools/problem_report.py" --step "<the step that failed>" --agent "<your name and version>" --error-file "<home>/po-kit-error.txt" --workspace "<workspace>"
```

Give `<workspace>` whether it is made yet or not: once it is there, the report knows by it the names of the PO's work, and takes them out.

When Python does not run, write the report yourself, in `<home>/po-kit-problem-report.md`, with `[name]`, `[folder]` or `[address]` in place of every name, folder, address and password:

```text
# PO Kit problem report

- Step that failed: <the step of this page>
- Agent: <your name and version>
- Kit: <what git -C "<kit>" describe --tags --always prints, or not there yet>
- System: <Windows or macOS, and its version>
- Python: does not run
- uv: <its version, or not found>
- Git: <its version, or not found>

## The error

<the error as it was printed>
```

Delete `po-kit-error.txt`, then read the report: where the name of a person, a client, an organisation or a project is left, put `[name]` in its place. Then show the PO the whole of it, correct what they still find in it, and give them the address where they can post it: https://github.com/adrien-mounier/po-kit/issues. Only they post it, or pass it on.

## Remove the kit

Say what goes and what stays, and wait for the PO's yes. `<skills>/po-kit-installation.json` gives each place.

1. With a `practice_workspace`, remove the example first:

   ```shell
   uv run --no-project --python 3.12 python "<kit>/workspace-template/tools/install.py" -RemovePractice "<practice_workspace>"
   ```

2. In `<skills>`, delete what `installed` lists, and nothing else: a file, or a folder that holds `installed-by-po-kit.txt`. Then delete `po-kit-installation.json`, and `po-kit-install` when it is there.
3. Look at what the folder `kit` names holds besides the kit:

   ```shell
   git -C "<kit>" status --short --ignored --untracked-files=normal
   ```

   When it prints nothing, delete the folder. When it prints a line or fails, the folder may hold the PO's own, as a workspace, an example, a backup or a file: delete nothing in it, and tell the PO where it is and what it holds.

**The workspace stays where it is**, with all of the PO's work: tell them where. uv and Git stay too, since other programs may use them.
