# PO Kit

An installable kit that turns a coding agent into a Product Owner's assistant. Vocabulary is in `GLOSSARY.md`; the build is specified in this repo's GitHub issues.

## Everything here is fictional

Fixtures, tests, scenarios, issues and commit messages use the fictional Example Bank and generic roles (the PO, the sponsor, the tech lead). The kit's own examples, in its routines, workspace rules, README and product description, are any organisation's and name no bank; a test in tests/test_kit.py keeps it so.

The owner's real material lives only in a workspace on their work machine. When the owner pastes or describes something from their employer, take the behaviour it reveals and restate it with Example Bank: real names, real projects, internal tool names and real documents never enter this repo, its issues or its commits.

## Two machines, two models

The kit is built and tested here with Claude Code. It runs on the owner's work machine under Codex CLI on Windows, whose shell is Windows PowerShell 5.1, with a different model; it runs the same on a Mac.

- The install page, `INSTALL.md`, holds the only instructions that depend on the agent or on the system, and is the only way a PO installs the kit: no document has them type a command. Its commands stand in blocks marked `powershell` (Windows), `sh` (a Mac or Git Bash) and `shell` (both); `tests/install_page.py` runs them as they are written, in the cloud on machines without `uv`. Up to its step 5 an agent reads the page of `main`, whatever the release: a change there reaches every new PO at once.
- Routines name no agent-specific and no connector-specific tool, so they run unchanged on both machines. A command a routine gives is one line that runs the same in any shell, its paths written with forward slashes.
- A routine is proven by its scenario passing, here and again on the work machine.

## Python only

- The kit is Python, standard library only, started through `uv` with Python 3.12: `uv run --no-project --python 3.12 python <file>`. Its tests use the standard library's runner: `uv run --no-project --python 3.12 python -m unittest discover -s tests`. A program of the kit starts another with the Python it runs on.
- One exception, set by spec #46 part 3: the weekly's one-slide visual, `workspace-template/tools/weekly/email_visual.py`, uses packages beyond the standard library (reportlab, python-pptx, pypdfium2: none under a licence that companies refuse, as the AGPL), which `uv run --no-project --python 3.12 --with <package>` brings at run time.
- The kit needs `uv`: the installer stops without it and never installs it. The PO's agent does, after their yes, as the install page says.
- Every file the kit writes is UTF-8 without a byte order mark.
- A reference file the routines share lies beside them in `routines/`, named `po-kit-<name>.md`; the installer copies every such file into the skills folder.
- The work machine's export (`.scratch/po-kit-work-export/`) is read, never run from and never committed. Copy what is needed into the repository, then run it there. `tests/compare_export.py` compares it with an install from the repository and ends with every difference given one of seven reasons: a change to a file the export holds updates that file's row in `tests/export-comparison.tsv`.
- The test that a workspace the PowerShell kit (`a58ecd6`) installed updates starts that kit in Windows PowerShell, which needs `uv` on its path.

## Publishing a release

The agent that maintains the kit publishes it, once the cloud checks pass on that commit of `main`: an annotated tag `v<major>.<minor>`, higher than the last (`git tag -a v1.4 -m "<what changes>"`, then `git push origin v1.4`), and the same text on the release page (`gh release create v1.4 --verify-tag --notes-from-tag`). The daily shows that message to every PO on one line, as it is: one or two plain sentences on what they can now do, no ticket number, no technical word. A published tag is never moved: a fault is corrected by the next release.

## Agent skills

### Issue tracker

Specs and tickets are GitHub issues in `adrien-mounier/po-kit`, via `gh`. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels, unchanged. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` at the root, `docs/adr/` created when the first decision needs recording. See `docs/agents/domain.md`.
