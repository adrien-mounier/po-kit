# PO Kit

An installable kit that turns a coding agent into a Product Owner's assistant. Vocabulary is in `GLOSSARY.md`; the build is specified in this repo's GitHub issues.

## Everything here is fictional

Examples, fixtures, tests, issues and commit messages use the fictional Example Bank and generic roles (the PO, the sponsor, the tech lead).

The owner's real material lives only in a workspace on their work machine. When the owner pastes or describes something from their employer, take the behaviour it reveals and restate it with Example Bank: real names, real subjects, internal tool names and real documents never enter this repo, its issues or its commits.

## Two machines, two models

The kit is built and tested here with Claude Code. It runs on the owner's work machine under Codex CLI on Windows, whose shell is Windows PowerShell 5.1, with a different model; it runs the same on a Mac.

- Routines name no agent-specific and no connector-specific tool, so they run unchanged on both machines. A command a routine gives is one line that runs the same in any shell, its paths written with forward slashes.
- A routine is proven by its scenario passing, here and again on the work machine.

## Python only

- The kit is Python, standard library only, started through `uv` with Python 3.12: `uv run --no-project --python 3.12 python <file>`. Its tests use the standard library's runner: `uv run --no-project --python 3.12 python -m unittest discover -s tests`. A program of the kit starts another with the Python it runs on.
- One exception, set by spec #46 part 3: the weekly's one-slide visual, `workspace-template/tools/weekly/email_visual.py`, uses packages beyond the standard library (reportlab, python-pptx, pymupdf), which `uv run --no-project --python 3.12 --with <package>` brings at run time.
- The kit needs `uv`: the installer stops without it and never installs it.
- Every file the kit writes is UTF-8 without a byte order mark.
- A reference file the routines share lies beside them in `routines/`, named `po-kit-<name>.md`; the installer copies every such file into the skills folder.
- The work machine's export (`.scratch/po-kit-work-export/`) is read, never run from and never committed. Copy what is needed into the repository, then run it there. `tests/compare_export.py` compares it with an install from the repository and ends with every difference given one of five reasons: a change to a file the export holds updates that file's row in `tests/export-comparison.tsv`.
- `tests/side_by_side.py` walks the old kit (`a58ecd6`) and the kit as it stands through the same journey: a change that makes them differ adds a row, with its reason, to `tests/side-by-side.tsv`. It and the old-kit test mode (`PO_KIT_TESTS_OLD_KIT=1`) start the old kit in Windows PowerShell, which needs `uv` on its path.

## Agent skills

### Issue tracker

Specs and tickets are GitHub issues in `adrien-mounier/po-kit`, via `gh`. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels, unchanged. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` at the root, `docs/adr/` created when the first decision needs recording. See `docs/agents/domain.md`.
