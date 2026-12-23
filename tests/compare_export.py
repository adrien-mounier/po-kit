"""Compares the work machine's export with an install of the kit from this repository.

    uv run --no-project --python 3.12 python tests/compare_export.py <export folder>

Installs the kit from this repository into a temporary folder, maps each file of the export's
installed/ tree to the file the install gives under its new name, and prints one line for each:
same, differs for a listed reason (with the number of lines that differ), differs for no listed
reason, or missing. Ends with a failure code while a file is missing or differs for no listed
reason. Not part of the default test run: the export is on the build machine only.

The new names and the reasons are rows of export-comparison.tsv, beside this script. Lines are
compared whatever their line endings, so the settings of a checkout change nothing, and a JSON file
by what it holds, whatever its layout.
"""
import difflib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent
ROWS = Path(__file__).resolve().parent / 'export-comparison.tsv'
REASONS = ('redaction repaired', 'public work merged', 'a name made generic', 'the parent folder removed', 'rewritten in Python (step 3)',
           'made neutral (step 4)', 'installation and care of the kit (step 5)')
# Written by the installer at every install, with the version it installs: never the same.
GENERATED = ('installed-by-po-kit.txt', 'kit-version.txt')


def read_rows(path):
    """The renames and the reasons of the rows file: {export path: new path} and {export path: reason}."""
    rows = {'rename': {}, 'reason': {}}
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.strip() or line.startswith('#'):
            continue
        kind, export_path, value = line.split('\t')[:3]
        if kind not in rows or (kind == 'reason' and value not in REASONS):
            raise ValueError(f'{path.name}: not a rename and not one of the seven reasons: {line}')
        if export_path in rows[kind]:
            raise ValueError(f'{path.name}: two {kind} rows for {export_path}: keep one')
        rows[kind][export_path] = value
    return rows


def lookup(table, path):
    """The row of a path: its own, or else that of the longest folder (written with a final /) holding it."""
    keys = [key for key in table if key == path or (key.endswith('/') and path.startswith(key))]
    return max(keys, key=len) if keys else None


def lines_of(path):
    text = path.read_bytes().decode('utf-8', errors='replace')
    if path.suffix == '.json':
        # What a JSON file holds, keys in their own order, laid out one value per line: the work
        # machine's installer wrote some of them again in another layout, which says nothing new.
        text = json.dumps(json.loads(text), ensure_ascii=False, indent=2)
    return text.splitlines()


def compare(export_installed, install, rows):
    """One line for each file of the export's installed/ tree, and whether any of them fails."""
    lines, failed = [], False
    for file in sorted(p for p in export_installed.rglob('*') if p.is_file() and p.name not in GENERATED):
        old = file.relative_to(export_installed).as_posix()
        renamed = lookup(rows['rename'], old)
        new = rows['rename'][renamed] + old[len(renamed):] if renamed else old
        where = old if new == old else f'{old} -> {new}'
        if not (install / new).is_file():
            lines.append(f'missing\t{where}')
            failed = True
            continue
        diff = difflib.unified_diff(lines_of(file), lines_of(install / new), n=0, lineterm='')
        differing = sum(1 for line in diff if line[:1] in '+-' and line[:3] not in ('+++', '---'))
        reason = lookup(rows['reason'], old)
        if not differing:
            lines.append(f'same\t{where}')
        elif reason:
            lines.append(f"differs, {rows['reason'][reason]} ({differing} lines)\t{where}")
        else:
            lines.append(f'differs for no listed reason ({differing} lines)\t{where}')
            failed = True
    return lines, failed


def main(export):
    rows = read_rows(ROWS)
    with tempfile.TemporaryDirectory(prefix='po-kit-compare-') as temporary:
        install = Path(temporary)
        # The installer commits the new workspace: it needs somebody to commit as.
        env = dict(os.environ, GIT_AUTHOR_NAME='PO Kit comparison', GIT_COMMITTER_NAME='PO Kit comparison',
                   GIT_AUTHOR_EMAIL='comparison@example.com', GIT_COMMITTER_EMAIL='comparison@example.com')
        run = subprocess.run([sys.executable, '-B', str(KIT_ROOT / 'workspace-template' / 'tools' / 'install.py'),
                              '-Workspace', str(install / 'workspace'), '-SkillsFolder', str(install / 'skills')],
                             capture_output=True, encoding='utf-8', errors='replace', env=env)
        if run.returncode:
            print(run.stdout + run.stderr)
            return 2
        lines, failed = compare(Path(export) / 'installed', install, rows)
    print('\n'.join(lines))
    return 1 if failed else 0


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('Give the path of the export: uv run --no-project --python 3.12 python tests/compare_export.py <export folder>')
    sys.exit(main(sys.argv[1]))
