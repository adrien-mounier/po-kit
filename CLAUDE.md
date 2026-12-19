# PO Kit

An installable kit that turns a coding agent into a Product Owner's assistant. Vocabulary is in `GLOSSARY.md`; the build is specified in this repo's GitHub issues.

## Everything here is fictional

Examples, fixtures, tests, issues and commit messages use the fictional Example Bank and generic roles (the PO, the sponsor, the tech lead).

The owner's real material lives only in a workspace on their work machine. When the owner pastes or describes something from their employer, take the behaviour it reveals and restate it with Example Bank: real names, real subjects, internal tool names and real documents never enter this repo, its issues or its commits.

## Two machines, two models

The kit is built and tested here with Claude Code. It runs on the owner's work machine under Codex CLI and Windows PowerShell 5.1, with a different model.

- Write every PowerShell script for Windows PowerShell 5.1, with no dependency but `uv` for the Python it starts, and run it in that edition before calling it done.
- Write every file the kit produces as UTF-8 without a byte order mark; 5.1's defaults do otherwise.
- Routines name no agent-specific and no connector-specific tool, so they run unchanged on both machines.
- A routine is proven by its scenario passing, here and again on the work machine.

## Two languages until step 3 of #45

The kit holds PowerShell and Python side by side until step 3 of #45 moves it to Python.

- New code is Python, standard library only, started through `uv`: `uv run --no-project python <file>`. Its tests use the standard library's runner: `uv run --no-project python -m unittest discover -s tests`.
- One exception, set by spec #46 part 3: the weekly's one-slide visual, `workspace-template/tools/weekly/email_visual.py`, uses packages beyond the standard library (reportlab, python-pptx, pymupdf), which `uv run --no-project --with <package>` brings at run time.
- The kit needs `uv`: the installer stops without it and never installs it. A PowerShell test that starts a Python tool needs `uv` on the path of Windows PowerShell.
- Existing PowerShell stays valid under Windows PowerShell 5.1.
- Every file the kit writes, in either language, is UTF-8 without a byte order mark.
- A reference file the routines share lies beside them in `routines/`, named `po-kit-<name>.md`; the installer copies every such file into the skills folder.
- The work machine's export (`.scratch/po-kit-work-export/`) is read, never run from and never committed. Copy what is needed into the repository, then run it there. `tests/compare_export.py` compares it with an install from the repository and ends with every difference given one of four reasons: a change to a file the export holds updates that file's row in `tests/export-comparison.tsv`.

## Agent skills

### Issue tracker

Specs and tickets are GitHub issues in `adrien-mounier/po-kit`, via `gh`. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels, unchanged. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` at the root, `docs/adr/` created when the first decision needs recording. See `docs/agents/domain.md`.
