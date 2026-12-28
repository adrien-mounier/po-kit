"""What apply writes down before it changes anything, so that a run that fails, or that is killed before its commit, is undone
and can simply be run again. Standard library only.

.git/po-kit-apply/ holds, for the length of the run: journal.json, with the notes to put back in the inbox and the copies of
messages to delete, and the files that the run rewrites outside the register, as they were. apply deletes it at its end. One
that the next operation finds, once it holds the lock (operation_lock.py), is that of a run that was killed.
"""
import json
import os
from pathlib import Path

from machine import git, put_in_place, remove
from operation_lock import APPLYING as FOLDER
from register import write_text

# The lines that wait for the PO, as waiting.py keeps them.
WAITING = '.git/po-kit-waiting.json'
# How the message of the commit that ends the run starts.
APPLIED = 'Apply proposal: '


def begin(workspace, names):
    """Keeps these files as they are, one that is absent as nothing."""
    folder = Path(workspace, FOLDER)
    remove(folder)
    folder.mkdir(parents=True)
    kept = {}
    for number, name in enumerate(names):
        kept[name] = Path(workspace, name).exists()
        if kept[name]:
            (folder / str(number)).write_bytes(Path(workspace, name).read_bytes())
    write(folder, {'head': git(workspace, 'rev-parse', 'HEAD'), 'kept': kept, 'notes': [], 'copied': []})


def write(folder, journal):
    write_text(folder / 'journal.tmp', json.dumps(journal, ensure_ascii=False))
    put_in_place(folder / 'journal.tmp', folder / 'journal.json')


def read(folder):
    return json.loads((folder / 'journal.json').read_text(encoding='utf-8'))


def will_place(workspace, notes, copied):
    """Says which notes the run moves, each from and to, and which copies it writes, before it does."""
    folder = Path(workspace, FOLDER)
    write(folder, {**read(folder), 'notes': notes, 'copied': copied})


def undo(workspace):
    """Puts everything back as the journal says, but for a run whose commit is made: gives whether it was. Stopped and run
    again, it goes on."""
    folder = Path(workspace, FOLDER)
    committed = False
    if (folder / 'journal.json').exists():
        journal = read(folder)
        committed = any(said.startswith(APPLIED) for said in git(workspace, 'log', '--format=%s', f"{journal['head']}..HEAD").splitlines())
        if committed:
            # They are those of before that commit: the next preview or apply keeps those of the proposal once corrected.
            remove(Path(workspace, WAITING))
        else:
            put_back(workspace, folder, journal)
    remove(folder)
    return committed


def put_back(workspace, folder, journal):
    for copy in journal['copied']:
        Path(workspace, copy).unlink(missing_ok=True)
    for original, archived in journal['notes']:
        # One that never moved is left alone.
        if os.path.exists(archived) and not os.path.exists(original):
            os.rename(archived, original)
    for number, (name, was_there) in enumerate(journal['kept'].items()):
        if was_there:
            Path(workspace, name).write_bytes((folder / str(number)).read_bytes())
        else:
            remove(Path(workspace, name))
    # Nothing was staged when the run started, and the register was as its last commit.
    git(workspace, 'reset', '-q')
    git(workspace, 'checkout', '-q', '--', 'register')
    git(workspace, 'clean', '-fdq', '--', 'register')
