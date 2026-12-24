"""What the installer, the update, the backup and the restore share about the machine they run on: a link
told from a folder, whether a place is in one, one removal and one move, git with nothing run on the way, and the
installation record, read and written. Standard library only.
"""
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import time
from types import SimpleNamespace

from register import stop, write_text

# The installation record, in the skills folder: install.py writes it.
RECORD = 'po-kit-installation.json'
# Where the installer makes a file or a folder before it moves it in: in the skills folder, or in the workspace's .git.
ASIDE = '.po-kit-installing'
# What git runs of its own accord stays off: the settings of this machine may name a folder of the
# workspace for its hooks, which would be a backup's.
NOTHING_RUN = {'GIT_CONFIG_COUNT': '2', 'GIT_CONFIG_KEY_0': 'core.hooksPath', 'GIT_CONFIG_VALUE_0': os.devnull,
               'GIT_CONFIG_KEY_1': 'core.fsmonitor', 'GIT_CONFIG_VALUE_1': 'false'}


def git(folder, *args, check=True, given=''):
    """Runs git in a folder and gives what it printed, None when it failed and check is False. A failure
    says what git said."""
    done = subprocess.run(['git', '-C', str(folder), *args], input=given.encode('utf-8'), capture_output=True, env=dict(os.environ, **NOTHING_RUN))
    if done.returncode and check:
        command = next(word for word in args if not word.startswith('-') and '=' not in word)
        raise OSError(f'git {command}: {" ".join(done.stderr.decode("utf-8", "replace").split())}')
    return None if done.returncode else done.stdout.decode('utf-8', 'replace').strip()


# --- Files and folders ----------------------------------------------------------------------------

def is_link(path):
    """A link, or a junction, which Windows makes without any right: what it points to is elsewhere."""
    return os.path.islink(path) or os.path.isjunction(path)


def is_in(place, folder):
    """Whether a place is a folder or in it, whatever the links and the case it is written with."""
    real = Path(os.path.realpath(place))
    return real.is_relative_to(os.path.realpath(folder)) or os.path.exists(folder) and any(
        around.exists() and around.samefile(folder) for around in (real, *real.parents))


def remove(path):
    """Removes a file, a folder whole, or a link and never what it points to; read-only files too, as
    git's, which Windows would keep. What is not there is no failure."""
    def writable(function, path, _):
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        function(path)
    if is_link(path):
        os.remove(path)
    elif os.path.isdir(path):
        shutil.rmtree(path, onexc=writable)
    elif os.path.exists(path):
        try:
            os.remove(path)
        except PermissionError as error:
            writable(os.remove, path, error)


def insisting(do, hindered=OSError):
    """Does what a program that is closing, a cloud folder's own or an antivirus may hinder for a moment."""
    for left in range(9, -1, -1):
        try:
            return do()
        except hindered:
            if not left:
                raise
            time.sleep(0.3)


def put_in_place(partial, final):
    """One move."""
    return insisting(lambda: os.replace(partial, final), PermissionError)


# --- The installation record ----------------------------------------------------------------------

def read_record(skills):
    """The installation record of a skills folder: kit, workspace, skills, installed, version, '' in one
    written before it held any, and practice, the practice workspace or None. workspace is the PO's own,
    None while they have none. None when the record is missing or cannot be read."""
    try:
        held = json.loads(Path(skills, RECORD).read_text(encoding='utf-8'))
        own, practice = (Path(held[name]) if name in held else None for name in ('workspace', 'practice_workspace'))
        return SimpleNamespace(kit=Path(held['kit']), workspace=own, practice=practice, skills=Path(skills),
                               installed=[str(name) for name in held['installed']], version=str(held.get('version', '')))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def write_record(skills, record):
    """Writes the installation record as read_record gives it, in one move."""
    places = {'workspace': record.workspace, 'practice_workspace': record.practice, 'kit': record.kit, 'skills_folder': record.skills}
    partial = os.path.join(skills, ASIDE)
    write_text(partial, json.dumps({**{name: Path(place).as_posix() for name, place in places.items() if place}, 'version': record.version,
                                    'installed': record.installed}, indent=2, ensure_ascii=False) + '\n')
    put_in_place(partial, os.path.join(skills, RECORD))


def skills_folder(workspace):
    """The skills folder the installer used for a workspace, or None."""
    return git(workspace, 'config', 'po-kit.skills-folder', check=False) or None


def installation(workspace):
    """The installation record of a workspace, once it is its own and the clone of the kit it names is there."""
    again = 'Nothing was changed. Run the installer of the kit on this workspace again: it writes that record.'
    skills = skills_folder(workspace)
    if not skills:
        stop(f'This workspace has no installation record, which says where the clone of the kit is on this machine. {again}')
    record = read_record(skills)
    if not record or not record.workspace:
        stop(f'The installation record, which says where the clone of the kit is on this machine, is missing or cannot be read: {Path(skills, RECORD)}. {again}')
    if not (record.kit / '.git').exists() or not (record.kit / 'workspace-template' / 'tools' / 'install.py').is_file():
        stop(f'The installation record names a clone of the kit that is not there: {record.kit}. Nothing was changed. '
             'Clone the kit again, then run its installer on this workspace.')
    if record.workspace.exists() and not record.workspace.samefile(workspace):
        stop(f'The installation record is that of another workspace: {record.workspace}. Nothing was changed. '
             'Run the installer of the kit on this one first.')
    return record


def quoted(name):
    """A folder as a line to paste gives it, the same in every shell but for a name that needs both kinds of
    quotes, given for the shell of this machine. PowerShell also takes the curly quotes for quotes."""
    if not re.search('[$`!"\u201c-\u201e]', name):
        return f'"{name}"'
    return "'" + (re.sub("(['\u2018-\u201b])", r'\1\1', name) if os.name == 'nt' else name.replace("'", "'\\''")) + "'"
