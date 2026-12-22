"""The migration: moves the data of a workspace made by an earlier kit, its settings older than format 2,
to the shape of this kit. The installer runs it at an update, from the clone of the kit:

  prepare   before the update writes anything: refuses a register with an unsaved change, then reads
            the settings and the register and runs every move on them in memory, and refuses a file
            it would write with an unsaved change, the agent's files under state/ aside. A refusal
            or a failure stops the update, which has changed nothing.
  commit    after the update's commit: writes what the moves changed, all or nothing, and commits it
            as one commit of its own.

A move is one file under tools/moves, run in the order of the file names. It says what it moves on its
first line and defines move(w), which changes w in place and returns the lines of the summary it adds,
none when it moved nothing:
  w.settings  the settings, as read_json reads them;
  w.records   every record of the register, by its path from the workspace (register/subjects/x.json);
  w.subjects  the records of the subjects among them;
  w.read(name), w.write(name, text)   any other file of the workspace, as text.
rename(fields, old, new), below, renames a field of the settings or of a record where it stands. A
record is written only when a move changed it; the settings always, at format 2. Standard library
only.
"""
import copy
import importlib.util
import json
import os
from pathlib import Path
import subprocess

from register import Stop, as_written, is_number, json_text, read_all_text, read_json, stop, within_depth, write_text

MOVES = Path(os.path.abspath(__file__)).parent / 'moves'
# The format of the settings this kit reads, and the migration writes.
FORMAT = 2


class Workspace:
    """The workspace as the moves see it. Nothing reaches the disk until every move has run."""
    def __init__(self, folder, settings):
        self.folder = folder
        self.settings = settings
        self.records = {path.relative_to(folder).as_posix(): read(path) for path in sorted((folder / 'register').rglob('*.json'))}
        self.texts = {}

    @property
    def subjects(self):
        return [record for path, record in self.records.items() if path.startswith('register/subjects/') and isinstance(record, dict)]

    def read(self, name):
        """A file of the workspace as text, as a move left it; None when there is none."""
        path = self.folder / name
        return self.texts[name] if name in self.texts else read_all_text(path) if path.exists() else None

    def write(self, name, text):
        self.texts[name] = text


def rename(fields, old, new):
    """Renames a field where it stands, whatever its case: True when the fields held it."""
    if not any(name.casefold() == old for name in fields):
        return False
    items = list(fields.items())
    fields.clear()
    fields.update((new if name.casefold() == old else name, value) for name, value in items)
    return True


def read(path):
    try:
        return read_json(path)
    except ValueError as error:
        raise ValueError(f'{path.name} cannot be read: {error}')


def prepare(folder):
    """The files the migration writes and the lines of its summary, or None when the settings are at
    format 2 already."""
    folder = Path(folder)
    try:
        settings = read(folder / 'settings.json')
        if is_number(settings.get('format_version')) and settings['format_version'] >= FORMAT:
            return None
        changes = unsaved(folder, 'register')
        if changes:
            stop('The register differs from its last commit: these files were changed outside the register tool, or left by a run that failed. '
                 'This update moves the register to the shape of the new kit, from its last commit only. Nothing was updated.',
                 *(f'- {name}' for name in changes),
                 'Put them back as they are in the last commit, then run this installer again.')
        w = Workspace(folder, settings)
        before = copy.deepcopy(w.records)
        summary = []
        for path in sorted(MOVES.glob('*.py')):
            spec = importlib.util.spec_from_file_location(f'moves.{path.stem}', path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            summary += module.move(w) or []
        w.settings['format_version'] = FORMAT
    except Stop:
        raise
    except Exception as error:
        stop(f'The workspace could not be moved to the shape of the new kit: {" ".join(str(error).split()) or type(error).__name__}. Nothing was updated.',
             'Correct the cause, then run this installer again.')
    files = {name: json_text(within_depth(record, 20)) + '\n' for name, record in w.records.items() if record != before[name]}
    # The settings keep the indent the PO edits them in.
    files['settings.json'] = json.dumps(as_written(w.settings), ensure_ascii=False, indent=2) + '\n'
    files.update(w.texts)
    # The migration never commits the PO's work in progress. The agent's files under state/ are left
    # unsaved between two applies, which commit them as they are: so does the migration.
    changes = unsaved(folder, *(name for name in files if not name.startswith('state/')))
    if changes:
        stop('These files differ from their last commit, and this update moves them to the shape of the new kit. Nothing was updated.',
             *(f'- {name}' for name in changes),
             'Save them in a commit, or put them back as they are in the last commit, then run this installer again.')
    return files, summary


def unsaved(folder, *paths):
    """The files under these paths that differ from the last commit, untracked ones too."""
    return [line[3:] for line in subprocess.run(['git', '-C', str(folder), 'status', '--porcelain', '--untracked-files=all', '--', *paths],
                                                stdout=subprocess.PIPE, encoding='utf-8', errors='replace', check=True).stdout.splitlines()]


def commit(folder, files, summary):
    """Writes the files and commits them as one commit; a failure puts every file back as it was."""
    folder = Path(folder)
    kept = {name: (folder / name).read_bytes() if (folder / name).exists() else None for name in files}
    git = lambda *args: subprocess.run(['git', '-C', str(folder), *args], stdout=subprocess.DEVNULL, check=True)
    try:
        for name, text in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            write_text(folder / name, text)
        git('add', '--', *files)
        git('commit', '-q', '-m', f'Migrate the workspace to format {FORMAT}', *(['-m', '\n'.join(summary)] if summary else []), '--', *files)
    except BaseException:
        for name, data in kept.items():
            if data is not None:
                (folder / name).write_bytes(data)
            elif (folder / name).exists():
                (folder / name).unlink()
        subprocess.run(['git', '-C', str(folder), 'reset', '-q', '--', *files])
        raise
